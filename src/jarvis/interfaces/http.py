from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from typing import Any

from jarvis.config import Settings
from jarvis.core.coordinator import Coordinator
from jarvis.core.sessions import Sessions
from jarvis.models.registry import build_provider
from jarvis.models.errors import ModelError
from jarvis.security import AccessPolicy
from jarvis.state import StateStore
from jarvis.tools.client import ToolsClient
from jarvis.text import nfc

LOGGER = logging.getLogger("jarvis.http")
MAX_BODY_BYTES = 64 * 1024
BODY_READ_TIMEOUT_SECONDS = 5


class RequestBodyError(ValueError):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


class JarvisHttpServer(ThreadingHTTPServer):
    def __init__(self, address, coordinator, handler):
        super().__init__(address, handler)
        self.coordinator = coordinator
        self.store = self.access = self.sessions = self.auth = None

    def server_close(self):
        coding = getattr(self, 'coding', None)
        if coding is not None:
            coding.close()
        sessions=getattr(self,'sessions',None)
        if sessions is not None:
            sessions.transport.close()
        super().server_close()


class JarvisRequestHandler(BaseHTTPRequestHandler):
    server: JarvisHttpServer

    def log_message(self, format: str, *args: Any):
        # No URL/query, identifiers, headers, cookies, body or exception text.
        LOGGER.info("http_request", extra={"path": "http", "status": getattr(self, "_last_status", "-")})

    def do_GET(self):
        if self.path == "/health":
            provider = self.server.coordinator.provider
            if hasattr(provider, "control_status"):
                try:
                    provider.control_status()
                except ModelError:
                    pass  # Transport uncertainty is not an activation failure.
            self._send_json({"status": "ok", "mode": self.server.coordinator.mode,
                             "provider": self.server.coordinator.provider_name,
                             "provider_status": self.server.coordinator.provider_status,
                             "readiness": getattr(provider, "readiness", None),
                             "last_confirmed_profile": getattr(provider, "last_confirmed_profile", None).summary()
                                 if getattr(provider, "last_confirmed_profile", None) else None,
                             "profile": self.server.coordinator.model_profile})
        elif self.path == "/ready":
            ready = self.server.coordinator.ready()
            self._send_json({"status": "ok" if ready else self.server.coordinator.provider_status,
                             "readiness": getattr(self.server.coordinator.provider, "readiness", None)}, 200 if ready else 503)
        else:
            self._send_json({"error": "No encontrado."}, 404)

    def do_POST(self):
        self.close_connection = True
        self._send_json({"error": "Sesión requerida."}, 401)

    def _read_json(self, max_bytes=MAX_BODY_BYTES):
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") is not None:
            raise RequestBodyError("Transfer-Encoding no admitido.", HTTPStatus.BAD_REQUEST)
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
            raise RequestBodyError("Content-Length inválido.", HTTPStatus.BAD_REQUEST)
        digits = lengths[0].lstrip("0") or "0"
        limit = str(max_bytes)
        if len(digits) > len(limit) or (len(digits) == len(limit) and digits > limit):
            raise RequestBodyError("El cuerpo supera el límite de este endpoint.", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        length = int(digits)
        self.connection.settimeout(BODY_READ_TIMEOUT_SECONDS)
        try:
            body = self.rfile.read(length)
        except TimeoutError as error:
            raise RequestBodyError("Tiempo de lectura agotado.", HTTPStatus.REQUEST_TIMEOUT) from error
        except OSError as error:
            raise RequestBodyError("No se pudo leer el cuerpo.", HTTPStatus.BAD_REQUEST) from error
        if len(body) != length:
            raise RequestBodyError("Cuerpo incompleto.", HTTPStatus.BAD_REQUEST)
        try:
            raw = body.decode("utf-8")
        except UnicodeDecodeError as error:
            raise RequestBodyError("UTF-8 inválido.", HTTPStatus.BAD_REQUEST) from error
        try:
            payload = json.loads(raw)
        except (ValueError, RecursionError) as error:
            raise RequestBodyError("JSON inválido.", HTTPStatus.BAD_REQUEST) from error
        if not isinstance(payload, dict):
            raise ValueError("El cuerpo debe ser un objeto JSON.")
        return payload

    def _stream(self, events):
        try:
            first = next(events)
            self.close_connection = True
            self._last_status = 200
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            def write(event):
                self.wfile.write(("data: " + json.dumps(nfc(event), ensure_ascii=False) + "\n\n").encode('utf-8'))
                self.wfile.flush()
            write(first)
            for event in events:
                write(event)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            pass
        finally:
            events.close()

    def _send_json(self, payload, status=HTTPStatus.OK):
        self._send_bytes(json.dumps(nfc(payload), ensure_ascii=False).encode('utf-8'), status, "application/json; charset=utf-8")

    def _send_text(self, body, content_type, status=HTTPStatus.OK):
        self._send_bytes(body.encode("utf-8"), status, content_type)

    def _send_bytes(self, body, status, content_type):
        self._last_status = int(status)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True


def make_server(settings: Settings):
    from jarvis.auth import AuthStore
    from jarvis.interfaces.account_http import AccountRequestHandler
    from urllib.parse import urlsplit
    origin = urlsplit(settings.public_origin)
    if origin.scheme not in ("http", "https") or not origin.hostname or origin.path or origin.query or origin.fragment or origin.username:
        raise ValueError("Origen público exacto http/https requerido.")
    provider = build_provider(settings.provider, settings.model_timeout, settings.model_profile)
    coordinator = Coordinator(provider, "local-cpu" if settings.provider == "llama-cpp-local" else "test")
    server = JarvisHttpServer((settings.host, settings.port), coordinator, AccountRequestHandler)
    server.public_origin = settings.public_origin
    # Even fake-test requires accounts. Without migration, APIs fail closed (503).
    if not settings.state_dir:
        server.server_close()
        raise ValueError("JARVIS_STATE_DIR requerido para cuentas, incluso fake-test.")
    server.store = StateStore(settings.state_dir)
    server.auth = AuthStore(server.store)
    server.coding = None
    import os
    if os.getenv('JARVIS_CODING_POLICY_FILE'):
        from jarvis.coding.policy import Policy
        from jarvis.coding.openhands import OpenHands
        from jarvis.coding.service import TaskService
        server.coding = TaskService(settings.state_dir, server.auth,
            Policy.load(os.environ['JARVIS_CODING_POLICY_FILE']),
            OpenHands(os.environ['JARVIS_OPENHANDS_ORIGIN'],
                      os.environ['JARVIS_OPENHANDS_KEY_FILE'], os.getenv('JARVIS_CODING_CA_FILE')))
        server.coding.start()
    from jarvis.model_library.client import LibraryClient
    import os
    server.library=LibraryClient(os.environ['JARVIS_LIBRARY_KEY_FILE']) if os.getenv('JARVIS_LIBRARY_KEY_FILE') else None
    if server.auth.ready:
        server.sessions = Sessions(server.store, provider, ToolsClient(settings.tools_token_file) if settings.tools_token_file else None, server.auth)
        from jarvis.voice.service import VoiceService
        from jarvis.recognition.service import RecognitionService
        server.voice = VoiceService(server.sessions)
        server.recognition = RecognitionService(server.sessions)
        server.auth.on_revoke = lambda owner: (server.sessions.revoke(owner), server.voice.cancel(owner), server.recognition.cancel(owner), server.library.revoke(owner) if server.library else None)
    if hasattr(provider, "control_key"):
        server.access = AccessPolicy(settings.admin_token_file, settings.public_origin)
        provider.control_key = server.access.token
        provider.dynamic_profiles = True
    return server


def serve(settings):
    server = make_server(settings)
    LOGGER.info("server_started", extra={"provider": server.coordinator.provider_name})
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("server_stopped")
    finally:
        server.server_close()
