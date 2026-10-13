from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from typing import Any

from jarvis.config import Settings
from jarvis.core.coordinator import Coordinator
from jarvis.models.registry import build_provider
from jarvis.models.errors import ModelError
from jarvis.state import StateStore
from jarvis.security import AccessPolicy
from jarvis.interfaces.settings_page import SETTINGS_HTML
from jarvis.interfaces.chat_page import CHAT_HTML
from jarvis.core.sessions import Sessions
from jarvis.tools.client import ToolsClient
from dataclasses import asdict
import os

LOGGER = logging.getLogger("jarvis.http")
MAX_BODY_BYTES = 64 * 1024
BODY_READ_TIMEOUT_SECONDS = 5


class RequestBodyError(ValueError):
    def __init__(self, message: str, status: HTTPStatus) -> None:
        super().__init__(message)
        self.status = status

INDEX_HTML = """<!doctype html>
<html lang="es">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Jarvis</title>
    <style>
      :root {
        color-scheme: light dark;
        font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        background: #f6f8fa;
        color: #1f2328;
      }
      * {
        box-sizing: border-box;
      }
      body {
        margin: 0;
        min-height: 100vh;
        padding: 24px 16px;
      }
      main {
        width: min(960px, 100%);
        margin: 0 auto;
        display: grid;
        gap: 16px;
        min-width: 0;
      }
      header {
        display: grid;
        gap: 6px;
      }
      h1 {
        margin: 0;
        font-size: 2rem;
        line-height: 1.1;
      }
      p {
        margin: 0;
        color: #59636e;
      }
      form {
        display: grid;
        gap: 10px;
      }
      textarea {
        min-height: 130px;
        resize: vertical;
        padding: 12px;
        font: inherit;
        border: 1px solid #d0d7de;
        border-radius: 6px;
      }
      button {
        justify-self: start;
        padding: 10px 14px;
        font: inherit;
        font-weight: 650;
        color: white;
        background: #0969da;
        border: 0;
        border-radius: 6px;
        cursor: pointer;
      }
      button:disabled {
        background: #8c959f;
        cursor: wait;
      }
      output {
        display: block;
        min-height: clamp(240px, 35vh, 400px);
        min-width: 0;
        line-height: 1.6;
        white-space: pre-wrap;
        overflow-wrap: anywhere;
        padding: 14px;
        border: 1px solid #d0d7de;
        border-radius: 6px;
        background: white;
      }
      .meta {
        font-size: 0.9rem;
        overflow-wrap: anywhere;
      }
      .reply-notice {
        padding: 12px 14px;
        border: 1px solid #9a6700;
        border-radius: 6px;
        background: #fff8c5;
        color: #633c01;
      }
      @media (prefers-color-scheme: dark) {
        :root {
          background: #0d1117;
          color: #e6edf3;
        }
        p {
          color: #8b949e;
        }
        .reply-notice {
          background: #341a00;
          color: #f2cc60;
          border-color: #9e6a03;
        }
        textarea, output {
          background: #161b22;
          color: #e6edf3;
          border-color: #30363d;
        }
      }
    </style>
  </head>
  <body>
    <main>
      <header>
        <h1>Jarvis</h1>
        <a href="/settings">Configuracion</a>
        <p id="provider-status">Consultando proveedor...</p>
        <p>Cada mensaje es independiente; no se conserva historial.</p>
      </header>
      <form id="chat-form">
        <label for="message">Mensaje</label>
        <textarea id="message" name="message" autofocus required>Hola Jarvis</textarea>
        <button type="submit">Enviar</button>
      </form>
      <p class="reply-notice" id="reply-notice" role="status" hidden></p>
      <output id="reply" aria-live="polite">La respuesta aparecera aqui.</output>
      <p class="meta" id="meta"></p>
    </main>
    <script>
      const form = document.querySelector("#chat-form");
      const message = document.querySelector("#message");
      const reply = document.querySelector("#reply");
      const meta = document.querySelector("#meta");
      const notice = document.querySelector("#reply-notice");
      const button = form.querySelector("button");

      fetch("/health").then(response => response.json()).then(payload => {
        document.querySelector("#provider-status").textContent = payload.provider;
      }).catch(() => {
        document.querySelector("#provider-status").textContent = "Servicio no disponible.";
      });

      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        button.disabled = true;
        reply.textContent = "Enviando...";
        meta.textContent = "";
        notice.hidden = true;
        notice.textContent = "";

        try {
          const response = await fetch("/api/chat", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({message: message.value})
          });
          const payload = await response.json();
          if (!response.ok) {
            throw new Error(payload.error || "Error desconocido");
          }
          reply.textContent = payload.reply;
          meta.textContent = `Proveedor: ${payload.provider} | Solicitud: ${payload.request_id}`;
          if (payload.truncated) {
            notice.textContent = "La respuesta puede estar incompleta: el modelo alcanzó su límite de generación.";
            notice.hidden = false;
          }
        } catch (error) {
          reply.textContent = `No se pudo obtener respuesta: ${error.message}`;
        } finally {
          button.disabled = false;
        }
      });
    </script>
  </body>
</html>
"""


class JarvisHttpServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], coordinator: Coordinator) -> None:
        super().__init__(server_address, JarvisRequestHandler)
        self.coordinator = coordinator
        self.store = None
        self.access = None
        self.sessions = None


class JarvisRequestHandler(BaseHTTPRequestHandler):
    server: JarvisHttpServer

    def log_message(self, format: str, *args: Any) -> None:
        LOGGER.info(
            "http_request",
            extra={"path": self.path, "status": getattr(self, "_last_status", "-")},
        )

    def do_GET(self) -> None:
        if self.path.startswith("/api/conversations"):
            if not self._authorize():
                return
            try:
                parts = self.path.strip("/").split("/")
                if len(parts) == 2:
                    self._send_json({"conversations": self.server.sessions.repository.list()})
                elif len(parts) == 3:
                    conversation = self.server.sessions.repository.get(parts[2])
                    self._send_json({**conversation, "effective_options": {**self.server.store.options(), **conversation["options"]}})
                else:
                    self._send_json({"error": "No encontrado"}, HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._send_json({"error": str(error)}, HTTPStatus.NOT_FOUND)
            return
        if self.path == "/settings":
            self._send_text(SETTINGS_HTML, "text/html; charset=utf-8")
            return
        if self.path == "/api/settings":
            if not self._authorize():
                return
            provider = self.server.coordinator.provider
            try:
                status = provider.control_status() if hasattr(provider, "control_status") else {
                    "provider": provider.name, "status": "fake-test", "profiles": [], "operation": None}
                provider.ready() if hasattr(provider, "ready") else None
                self._send_json({**status, "options": self.server.store.options(),
                                 "capabilities": asdict(provider.capabilities),
                                 "browsing": {"enabled_in_deployment": self.server.sessions.tools is not None,
                                              "backend": os.getenv("JARVIS_SEARCH_BACKEND", "wikipedia")}})
            except ModelError as error:
                self._send_json({"error": str(error), "code": error.code}, HTTPStatus(error.status))
            return
        if self.path == "/" or self.path == "/index.html":
            self._send_text(CHAT_HTML if self.server.sessions else INDEX_HTML, "text/html; charset=utf-8")
            return
        if self.path == "/health":
            self._send_json(
                {
                    "status": "ok",
                    "mode": self.server.coordinator.mode,
                    "provider": self.server.coordinator.provider_name,
                    "provider_status": self.server.coordinator.provider_status,
                    "profile": self.server.coordinator.model_profile,
                }
            )
            return
        if self.path == "/ready":
            ready = self.server.coordinator.ready()
            self._send_json({"status": "ok" if ready else "unavailable"},
                            HTTPStatus.OK if ready else HTTPStatus.SERVICE_UNAVAILABLE)
            return
        self._send_json({"error": "No encontrado."}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if self.path.startswith("/api/conversations") or self.path == "/api/cancel":
            if not self._authorize(mutation=True):
                self.close_connection = True
                return
            try:
                payload = self._read_json()
                parts = self.path.strip("/").split("/")
                if self.path == "/api/cancel":
                    self._send_json({"cancelled": self.server.sessions.cancel(payload.get("request_id"))})
                elif len(parts) == 2:
                    self._send_json(self.server.sessions.repository.create(payload.get("title", "Nueva conversacion")), HTTPStatus.CREATED)
                elif len(parts) == 4 and parts[3] == "delete":
                    self.server.sessions.delete(parts[2])
                    self._send_json({"deleted": True})
                elif len(parts) == 4 and parts[3] == "options":
                    self._send_json(self.server.sessions.repository.update_options(parts[2], payload))
                elif len(parts) == 4 and parts[3] == "reset-options":
                    self._send_json(self.server.sessions.repository.reset_options(parts[2]))
                elif len(parts) == 4 and parts[3] == "stream":
                    if type(payload.get("continue", False)) is not bool:
                        raise ValueError("continue debe ser booleano.")
                    if type(payload.get("web_requested", False)) is not bool:
                        raise ValueError("web_requested debe ser booleano.")
                    if not payload.get("continue", False):
                        message = payload.get("message")
                        if not isinstance(message, str) or not message.strip() or len(message.encode("utf-8")) > 4096:
                            raise ValueError("Mensaje no vacio y maximo 4 KiB requerido.")
                    self._stream(self.server.sessions.stream(parts[2], payload.get("message"), payload.get("continue", False),
                                                            payload.get("web_requested", False)))
                else:
                    self._send_json({"error": "No encontrado"}, HTTPStatus.NOT_FOUND)
            except RequestBodyError as error:
                self.close_connection = True
                self._send_json({"error": str(error)}, error.status)
            except ValueError as error:
                self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except ModelError as error:
                self._send_json({"error": str(error), "code": error.code}, HTTPStatus(error.status))
            return
        if self.path in ("/api/settings", "/api/models/activate"):
            if not self._authorize(mutation=True):
                self.close_connection = True
                return
            try:
                payload = self._read_json()
                if self.path == "/api/settings":
                    self._send_json({"options": self.server.store.update_options(payload)})
                else:
                    provider = self.server.coordinator.provider
                    if not hasattr(provider, "activate"):
                        raise ValueError("fake-test no activa modelos reales.")
                    if not self.server.sessions.slot.acquire(blocking=False):
                        from jarvis.models.errors import ModelBusy
                        raise ModelBusy("Terminar o cancelar la conversacion activa antes de cambiar modelo.")
                    try:
                        operation = provider.activate(payload.get("profile"))
                        self._send_json(operation, HTTPStatus.ACCEPTED)
                    finally:
                        self.server.sessions.slot.release()
            except RequestBodyError as error:
                self.close_connection = True
                self._send_json({"error": str(error)}, error.status)
            except ValueError as error:
                self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except ModelError as error:
                self._send_json({"error": str(error), "code": error.code}, HTTPStatus(error.status))
            return
        if self.path != "/api/chat":
            self._send_json({"error": "No encontrado."}, HTTPStatus.NOT_FOUND)
            return

        try:
            payload = self._read_json()
            result = self.server.coordinator.handle_message(payload.get("message"))
        except RequestBodyError as error:
            self.close_connection = True
            self._send_json({"error": str(error)}, error.status)
            return
        except ModelError as error:
            self._send_json({"error": str(error), "code": error.code}, HTTPStatus(error.status))
            return
        except ValueError as error:
            self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            return

        self._send_json(
            {
                "request_id": result.request_id,
                "mode": result.mode,
                "provider": result.provider,
                "reply": result.reply,
                "usage": {"prompt_tokens": result.prompt_tokens,
                          "completion_tokens": result.completion_tokens},
                "finish_reason": result.finish_reason,
                "truncated": result.finish_reason == "length",
                "profile": self.server.coordinator.model_profile,
            }
        )

    def _read_json(self) -> dict[str, Any]:
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") is not None:
            raise RequestBodyError("Transfer-Encoding no admitido.", HTTPStatus.BAD_REQUEST)
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
            raise RequestBodyError("Content-Length invalido.", HTTPStatus.BAD_REQUEST)
        # Compare decimal strings before int conversion, including very large headers.
        digits = lengths[0].lstrip("0") or "0"
        limit = str(MAX_BODY_BYTES)
        if len(digits) > len(limit) or (len(digits) == len(limit) and digits > limit):
            raise RequestBodyError("El cuerpo supera 64 KiB.", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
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
            raw_body = body.decode("utf-8")
        except UnicodeDecodeError as error:
            raise RequestBodyError("UTF-8 invalido.", HTTPStatus.BAD_REQUEST) from error
        try:
            payload = json.loads(raw_body)
        except (ValueError, RecursionError) as error:
            raise RequestBodyError("JSON invalido.", HTTPStatus.BAD_REQUEST) from error
        if not isinstance(payload, dict):
            raise ValueError("El cuerpo debe ser un objeto JSON.")
        return payload

    def _authorize(self, mutation=False):
        if self.server.store is None or self.server.access is None:
            self._send_json({"error": "Configuracion persistente no habilitada."}, HTTPStatus.SERVICE_UNAVAILABLE)
            return False
        if not self.server.access.allows(self.headers, mutation):
            self._send_json({"error": "No autorizado u origen invalido."}, HTTPStatus.FORBIDDEN)
            return False
        return True

    def _stream(self, events):
        # Start the generator before committing headers (busy can remain HTTP429).
        try:
            first = next(events)
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            def write(event):
                self.wfile.write(("data: " + json.dumps(event, ensure_ascii=True) + "\n\n").encode())
                self.wfile.flush()
            write(first)
            for event in events:
                write(event)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            pass
        finally:
            events.close()  # Generator cleanup cancels its own request, never another.

    def _send_json(
        self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK
    ) -> None:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self._send_bytes(body, status, "application/json; charset=utf-8")

    def _send_text(
        self, body: str, content_type: str, status: HTTPStatus = HTTPStatus.OK
    ) -> None:
        self._send_bytes(body.encode("utf-8"), status, content_type)

    def _send_bytes(
        self, body: bytes, status: HTTPStatus, content_type: str
    ) -> None:
        self._last_status = int(status)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)


def make_server(settings: Settings) -> JarvisHttpServer:
    provider = build_provider(settings.provider, settings.model_timeout, settings.model_profile)
    coordinator = Coordinator(provider=provider, mode="local-cpu" if settings.provider == "llama-cpp-local" else "test")
    server = JarvisHttpServer((settings.host, settings.port), coordinator)
    if settings.state_dir:
        server.access = AccessPolicy(settings.admin_token_file, settings.public_origin)
        server.store = StateStore(settings.state_dir)
        coordinator.options_store = server.store
        server.sessions = Sessions(server.store, provider, ToolsClient(settings.tools_token_file) if settings.tools_token_file else None)
        if hasattr(provider, "control_key"):
            provider.control_key = server.access.token
            provider.dynamic_profiles = True
    return server


def serve(settings: Settings) -> None:
    server = make_server(settings)
    LOGGER.info(
        "server_started",
        extra={
            "path": f"http://{settings.host}:{settings.port}",
            "provider": server.coordinator.provider_name,
        },
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("server_stopped")
    finally:
        server.server_close()
