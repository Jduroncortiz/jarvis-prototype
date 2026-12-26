"""Scoped machine-to-machine voice API for HomeVoice (/api/v1/voice/*).

Reuses the existing Jarvis Coordinator and active model provider without
weakening browser session, CSRF, or Origin checks on any existing endpoint.
"""
from collections import OrderedDict
import hmac
import json
import os
from pathlib import Path
import threading
import time
from typing import Any
from uuid import uuid4

from jarvis.models.errors import ModelError

CAPABILITIES_PATH = "/api/v1/voice/capabilities"
QUERY_PATH = "/api/v1/voice/query"
MAX_BODY_BYTES = 16 * 1024
MAX_TEXT_BYTES = 4096
MAX_CONTEXT_CHARS = 1024
MAX_CONVERSATIONS = 64
MAX_TURNS_PER_CONVERSATION = 12
MAX_REQUEST_CACHE = 256


class _VoiceApiState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.conversations: OrderedDict[str, tuple[str, list[dict[str, str]]]] = OrderedDict()
        self.request_cache: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()

    def get_or_create_conversation(self, client_id: str, conversation_id: str | None) -> tuple[str, list[dict[str, str]]]:
        cid = (conversation_id or "").strip() or str(uuid4())
        with self.lock:
            existing = self.conversations.get(cid)
            if existing is not None:
                owner, history = existing
                if owner != client_id:
                    raise PermissionError("conversation_forbidden")
                self.conversations.move_to_end(cid)
                return cid, list(history)
            self.conversations[cid] = (client_id, [])
            while len(self.conversations) > MAX_CONVERSATIONS:
                self.conversations.popitem(last=False)
            return cid, []

    def append_turn(self, client_id: str, conversation_id: str, user_text: str, reply_text: str) -> None:
        with self.lock:
            existing = self.conversations.get(conversation_id)
            if existing is None or existing[0] != client_id:
                return
            history = existing[1]
            history.append({"role": "user", "content": user_text})
            history.append({"role": "assistant", "content": reply_text})
            if len(history) > MAX_TURNS_PER_CONVERSATION * 2:
                del history[: len(history) - MAX_TURNS_PER_CONVERSATION * 2]
            self.conversations.move_to_end(conversation_id)

    def get_cached(self, client_id: str, request_id: str) -> dict[str, Any] | None:
        with self.lock:
            cached = self.request_cache.get((client_id, request_id))
            if cached is not None:
                self.request_cache.move_to_end((client_id, request_id))
                return dict(cached)
            return None

    def put_cached(self, client_id: str, request_id: str, payload: dict[str, Any]) -> None:
        with self.lock:
            key = (client_id, request_id)
            self.request_cache[key] = dict(payload)
            self.request_cache.move_to_end(key)
            while len(self.request_cache) > MAX_REQUEST_CACHE:
                self.request_cache.popitem(last=False)


def _state(server) -> _VoiceApiState:
    state = getattr(server, "_voice_api_state", None)
    if state is None:
        state = _VoiceApiState()
        server._voice_api_state = state
    return state


def _load_voice_token(server) -> str:
    configured = getattr(server, "voice_token", None)
    if isinstance(configured, str) and configured.strip():
        return configured.strip()
    token_file = os.getenv("JARVIS_VOICE_TOKEN_FILE", "").strip()
    if token_file:
        path = Path(token_file)
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return os.getenv("JARVIS_VOICE_TOKEN", "").strip()


def _authenticate(handler) -> tuple[bool, int, str]:
    expected = _load_voice_token(handler.server)
    if not expected:
        return False, 503, "voice_api_disabled"
    auth_headers = handler.headers.get_all("Authorization", [])
    if len(auth_headers) != 1 or not auth_headers[0].startswith("Bearer "):
        return False, 401, "invalid_voice_token"
    supplied = auth_headers[0][7:].strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        return False, 401, "invalid_voice_token"
    return True, 200, "ok"


def handle(handler, mutation: bool = False) -> bool:
    path = handler.path
    if path not in (CAPABILITIES_PATH, QUERY_PATH):
        return False

    if not mutation and path == CAPABILITIES_PATH:
        ok, status, err = _authenticate(handler)
        if not ok:
            handler._send_json({"ok": False, "error": err}, status)
            return True
        coord = handler.server.coordinator
        profile = coord.model_profile
        handler._send_json(
            {
                "ok": True,
                "api_version": "1",
                "provider": coord.provider_name,
                "provider_status": coord.provider_status,
                "ready": coord.ready(),
                "model": (profile or {}).get("name") if isinstance(profile, dict) else coord.provider_name,
                "capabilities": {
                    "multi_turn": True,
                    "streaming": False,
                    "local_clock": True,
                    "web_search": False,
                    "home_control": False,
                    "max_text_bytes": MAX_TEXT_BYTES,
                    "max_turns_per_conversation": MAX_TURNS_PER_CONVERSATION,
                },
            }
        )
        return True

    if mutation and path == QUERY_PATH:
        ok, status, err = _authenticate(handler)
        if not ok:
            handler._send_json({"ok": False, "error": err}, status)
            return True
        try:
            body = handler._read_json(MAX_BODY_BYTES)
        except Exception:
            handler._send_json({"ok": False, "error": "invalid_request_body"}, 400)
            return True

        request_id = str(body.get("request_id", "")).strip()
        client_id = str(body.get("client_id", "")).strip()
        conversation_id = body.get("conversation_id")
        text = body.get("text")
        context = body.get("context", "")

        if not request_id or len(request_id) > 80:
            handler._send_json({"ok": False, "error": "invalid_request_id"}, 400)
            return True
        if not client_id or len(client_id) > 80:
            handler._send_json({"ok": False, "error": "invalid_client_id"}, 400)
            return True
        if not isinstance(text, str) or not text.strip():
            handler._send_json({"ok": False, "error": "empty_text"}, 400)
            return True
        clean_text = text.strip()
        if len(clean_text.encode("utf-8")) > MAX_TEXT_BYTES:
            handler._send_json({"ok": False, "error": "text_too_large"}, 413)
            return True
        if context is not None and not isinstance(context, str):
            handler._send_json({"ok": False, "error": "invalid_context"}, 400)
            return True
        clean_context = (context or "").strip()[:MAX_CONTEXT_CHARS]

        state = _state(handler.server)
        cached = state.get_cached(client_id, request_id)
        if cached is not None:
            cached["duplicate"] = True
            handler._send_json(cached, 200)
            return True

        try:
            conv_id, history = state.get_or_create_conversation(client_id, conversation_id if isinstance(conversation_id, str) else None)
        except PermissionError:
            handler._send_json({"ok": False, "request_id": request_id, "error": "conversation_forbidden"}, 403)
            return True

        prompt_parts = []
        if clean_context:
            prompt_parts.append(clean_context)
        if history:
            recent_lines = [f"{t['role']}: {t['content']}" for t in history[-6:]]
            prompt_parts.append("Contexto reciente:\n" + "\n".join(recent_lines))
        prompt_parts.append(clean_text)
        composed = "\n\n".join(prompt_parts)
        if len(composed.encode("utf-8")) > MAX_TEXT_BYTES:
            composed = clean_text

        t0 = time.monotonic()
        try:
            result = handler.server.coordinator.handle_message(composed, request_id=request_id)
        except ModelError as exc:
            handler._send_json(
                {
                    "ok": False,
                    "request_id": request_id,
                    "conversation_id": conv_id,
                    "error": getattr(exc, "code", "model_error"),
                },
                getattr(exc, "status", 503),
            )
            return True
        except ValueError as exc:
            handler._send_json(
                {"ok": False, "request_id": request_id, "conversation_id": conv_id, "error": str(exc)},
                400,
            )
            return True

        latency_ms = int((time.monotonic() - t0) * 1000)
        state.append_turn(client_id, conv_id, clean_text, result.reply)
        profile = handler.server.coordinator.model_profile
        model_name = (profile or {}).get("name") if isinstance(profile, dict) else result.provider
        response = {
            "ok": True,
            "request_id": result.request_id,
            "conversation_id": conv_id,
            "reply": result.reply,
            "provider": result.provider,
            "model": model_name,
            "finish_reason": result.finish_reason or "stop",
            "duplicate": False,
            "latency_ms": latency_ms,
        }
        state.put_cached(client_id, request_id, response)
        handler._send_json(response, 200)
        return True

    handler._send_json({"ok": False, "error": "method_not_allowed"}, 405)
    return True
