from __future__ import annotations

import hashlib
import hmac
import json
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from store import AdapterError, ExecutionStore, utc_now_epoch


DEFAULT_SERVICE_ROLES: dict[str, str] = {
    "jarvis-web": "jarvis-web",
    "openclaw-telegram-bridge": "telegram-bridge",
}

ROLE_ALLOWED_ROUTES: dict[str, tuple[tuple[str, str], ...]] = {
    "jarvis-web": (
        ("GET", "/v1/capabilities"),
        ("PUT", "/v1/config/repositories"),
        ("POST", "/v1/executions"),
        ("GET", "/v1/executions/{id}"),
        ("GET", "/v1/executions/{id}/events"),
        ("POST", "/v1/executions/{id}/cancel"),
        ("GET", "/v1/executions/{id}/result"),
    ),
    "telegram-bridge": (),
}


def compute_hmac_signature(
    secret: bytes,
    service_id: str,
    key_id: str,
    method: str,
    raw_path_and_query: str,
    timestamp: str,
    nonce: str,
    body_bytes: bytes,
    telegram_user_id: str = "",
) -> tuple[str, str]:
    body_sha256 = hashlib.sha256(body_bytes).hexdigest()
    signed_bytes = b"\n".join(
        f.encode("utf-8")
        for f in (
            service_id,
            key_id,
            method,
            raw_path_and_query,
            timestamp,
            nonce,
            body_sha256,
            telegram_user_id,
        )
    )
    sig = hmac.new(secret, signed_bytes, hashlib.sha256).hexdigest()
    return body_sha256, sig


def _route_pattern(method: str, path_only: str) -> tuple[str, str]:
    if path_only in ("/v1/capabilities", "/v1/config/repositories", "/v1/executions"):
        return (method, path_only)
    if re.fullmatch(r"/v1/executions/[^/]+", path_only):
        return (method, "/v1/executions/{id}")
    if re.fullmatch(r"/v1/executions/[^/]+/events", path_only):
        return (method, "/v1/executions/{id}/events")
    if re.fullmatch(r"/v1/executions/[^/]+/cancel", path_only):
        return (method, "/v1/executions/{id}/cancel")
    if re.fullmatch(r"/v1/executions/[^/]+/result", path_only):
        return (method, "/v1/executions/{id}/result")
    return (method, path_only)


class ExecutionAdapterServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        store: ExecutionStore,
        service_keys: dict[str, dict[str, bytes]],
        service_roles: dict[str, str] | None = None,
        clock_fn: Any = utc_now_epoch,
        max_skew_seconds: int = 60,
    ) -> None:
        super().__init__(server_address, AdapterRequestHandler)
        self.store = store
        self.service_keys = service_keys
        self.service_roles = dict(DEFAULT_SERVICE_ROLES)
        if service_roles:
            self.service_roles.update(service_roles)
        self.clock_fn = clock_fn
        self.max_skew_seconds = max_skew_seconds


class AdapterRequestHandler(BaseHTTPRequestHandler):
    server: ExecutionAdapterServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_error(self, err: AdapterError, request_id: str) -> None:
        self._send_json(
            err.http_status,
            {
                "contract_version": "1.2",
                "request_id": request_id,
                "error": {
                    "code": err.code,
                    "message": err.message,
                    "retryable": err.retryable,
                    "details": err.details,
                },
            },
        )

    def _authenticate(self, body_bytes: bytes) -> str:
        service_id = self.headers.get("X-Service-Id", "")
        key_id = self.headers.get("X-Key-Id", "")
        timestamp_str = self.headers.get("X-Timestamp", "")
        nonce = self.headers.get("X-Nonce", "")
        body_hash_hdr = self.headers.get("X-Body-SHA256", "")
        sig_hdr = self.headers.get("X-Signature", "")
        tg_user_id = self.headers.get("X-Telegram-User-Id", "")

        if not all([service_id, key_id, timestamp_str, nonce, body_hash_hdr, sig_hdr]):
            raise AdapterError(401, "UNAUTHORIZED", "Missing required HMAC authentication headers.")

        keys_for_service = self.server.service_keys.get(service_id)
        if not keys_for_service or key_id not in keys_for_service:
            raise AdapterError(401, "UNAUTHORIZED", "Unknown X-Service-Id or X-Key-Id.")

        try:
            ts = int(timestamp_str)
        except ValueError:
            raise AdapterError(401, "UNAUTHORIZED", "Invalid X-Timestamp.")

        now = int(self.server.clock_fn())
        if abs(now - ts) > self.server.max_skew_seconds:
            raise AdapterError(401, "TIMESTAMP_SKEW", "Request timestamp outside allowed skew window.")

        expected_body_hash, expected_sig = compute_hmac_signature(
            secret=keys_for_service[key_id],
            service_id=service_id,
            key_id=key_id,
            method=self.command,
            raw_path_and_query=self.path,
            timestamp=timestamp_str,
            nonce=nonce,
            body_bytes=body_bytes,
            telegram_user_id=tg_user_id,
        )

        if not hmac.compare_digest(body_hash_hdr, expected_body_hash):
            raise AdapterError(401, "BODY_HASH_MISMATCH", "X-Body-SHA256 does not match request body.")

        if not hmac.compare_digest(sig_hdr, expected_sig):
            raise AdapterError(401, "INVALID_SIGNATURE", "HMAC signature verification failed.")

        self.server.store.check_and_record_nonce(service_id, nonce, now)
        return service_id

    def _authorize_route(self, service_id: str, path_only: str) -> None:
        role = self.server.service_roles.get(service_id)
        if role not in ROLE_ALLOWED_ROUTES:
            raise AdapterError(
                403,
                "FORBIDDEN",
                f"Service '{service_id}' has unconfigured or disallowed role '{role}'.",
                details={"service_id": service_id, "role": role},
            )
        allowed = ROLE_ALLOWED_ROUTES[role]
        route_key = _route_pattern(self.command, path_only)
        if route_key not in allowed:
            raise AdapterError(
                403,
                "FORBIDDEN",
                f"Role '{role}' is not authorized for {self.command} {path_only}.",
                details={"service_id": service_id, "role": role, "route": f"{self.command} {path_only}"},
            )

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        return self.rfile.read(length) if length > 0 else b""

    def _dispatch_request(self) -> None:
        request_id = f"req_{uuid.uuid4()}"
        try:
            if self.command == "GET" and self.path == "/healthz":
                self._send_json(200, {"ok": True, "production_dispatch_enabled": self.server.store.production_dispatch_enabled})
                return

            body_bytes = self._read_body()
            service_id = self._authenticate(body_bytes)
            path_only, _, query_str = self.path.partition("?")
            self._authorize_route(service_id, path_only)

            if self.command == "GET" and path_only == "/v1/capabilities":
                self._send_json(
                    200,
                    {
                        "contract_version": "1.2",
                        "supported_major_versions": [1],
                        "adapter_version": "0.1.0",
                        "production_dispatch_enabled": self.server.store.production_dispatch_enabled,
                        "features": [
                            "async_accept",
                            "snapshot_rev",
                            "config_rev_allowlist",
                            "hmac_v1",
                            "event_cursor_eviction",
                            "cursor_zero_gap_detection",
                        ],
                        "openhands_image_digest": "ghcr.io/openhands/openhands@sha256:17d0648956f9c181ca4ee18bd8e87a6e1bc1ddeee3862395a92bdb33d38653c8",
                        "sandbox_image_digest": "ghcr.io/openhands/agent-server@sha256:7a308731fed9ba6ace79e97fbab0b6e11fa48b8fe49510c5124163bc03ddf9d5",
                    },
                )
                return

            if self.command == "PUT" and path_only == "/v1/config/repositories":
                data = json.loads(body_bytes.decode("utf-8"))
                res = self.server.store.put_repository_config(data.get("config_rev", ""), data.get("projects", []))
                self._send_json(200, res)
                return

            if self.command == "POST" and path_only == "/v1/executions":
                data = json.loads(body_bytes.decode("utf-8"))
                code, res = self.server.store.submit_execution(service_id, data)
                self._send_json(code, res)
                return

            m_exec = re.fullmatch(r"/v1/executions/([^/]+)", path_only)
            if self.command == "GET" and m_exec:
                res = self.server.store.get_execution_status(m_exec.group(1))
                self._send_json(200, res)
                return

            m_events = re.fullmatch(r"/v1/executions/([^/]+)/events", path_only)
            if self.command == "GET" and m_events:
                params = dict(p.split("=", 1) for p in query_str.split("&") if "=" in p)
                cursor = int(params.get("cursor", "0"))
                limit = int(params.get("limit", "50"))
                res = self.server.store.get_events(m_events.group(1), cursor=cursor, limit=limit)
                self._send_json(200, res)
                return

            m_cancel = re.fullmatch(r"/v1/executions/([^/]+)/cancel", path_only)
            if self.command == "POST" and m_cancel:
                data = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
                code, res = self.server.store.request_cancel(m_cancel.group(1), reason=data.get("reason", ""))
                self._send_json(code, res)
                return

            m_result = re.fullmatch(r"/v1/executions/([^/]+)/result", path_only)
            if self.command == "GET" and m_result:
                res = self.server.store.get_execution_result(m_result.group(1))
                self._send_json(200, res)
                return

            raise AdapterError(404, "NOT_FOUND", f"No route for {self.command} {path_only}")
        except AdapterError as exc:
            self._send_error(exc, request_id)
        except json.JSONDecodeError:
            self._send_error(AdapterError(400, "INVALID_JSON", "Malformed JSON request body."), request_id)
        except Exception as exc:
            self._send_error(AdapterError(500, "INTERNAL_ERROR", str(exc)), request_id)

    def do_GET(self) -> None:
        self._dispatch_request()

    def do_POST(self) -> None:
        self._dispatch_request()

    def do_PUT(self) -> None:
        self._dispatch_request()
