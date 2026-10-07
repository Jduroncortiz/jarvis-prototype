from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from typing import Any

from jarvis.config import Settings
from jarvis.core.coordinator import Coordinator
from jarvis.models.registry import build_provider

LOGGER = logging.getLogger("jarvis.http")

INDEX_HTML = """<!doctype html>
<html lang="es">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Jarvis - modo de prueba</title>
    <style>
      :root {
        color-scheme: light dark;
        font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        background: #f6f8fa;
        color: #1f2328;
      }
      body {
        margin: 0;
        min-height: 100vh;
        display: grid;
        place-items: center;
      }
      main {
        width: min(760px, calc(100vw - 32px));
        display: grid;
        gap: 16px;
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
        min-height: 120px;
        white-space: pre-wrap;
        padding: 14px;
        border: 1px solid #d0d7de;
        border-radius: 6px;
        background: white;
      }
      .meta {
        font-size: 0.9rem;
      }
      @media (prefers-color-scheme: dark) {
        :root {
          background: #0d1117;
          color: #e6edf3;
        }
        p {
          color: #8b949e;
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
        <p>Modo de prueba con proveedor ficticio determinista. No es IA real.</p>
      </header>
      <form id="chat-form">
        <label for="message">Mensaje</label>
        <textarea id="message" name="message" autofocus required>Hola Jarvis</textarea>
        <button type="submit">Enviar</button>
      </form>
      <output id="reply" aria-live="polite">La respuesta aparecera aqui.</output>
      <p class="meta" id="meta"></p>
    </main>
    <script>
      const form = document.querySelector("#chat-form");
      const message = document.querySelector("#message");
      const reply = document.querySelector("#reply");
      const meta = document.querySelector("#meta");
      const button = form.querySelector("button");

      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        button.disabled = true;
        reply.textContent = "Enviando...";
        meta.textContent = "";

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


class JarvisRequestHandler(BaseHTTPRequestHandler):
    server: JarvisHttpServer

    def log_message(self, format: str, *args: Any) -> None:
        LOGGER.info(
            "http_request",
            extra={"path": self.path, "status": getattr(self, "_last_status", "-")},
        )

    def do_GET(self) -> None:
        if self.path == "/" or self.path == "/index.html":
            self._send_text(INDEX_HTML, "text/html; charset=utf-8")
            return
        if self.path == "/health":
            self._send_json(
                {
                    "status": "ok",
                    "mode": self.server.coordinator.mode,
                    "provider": self.server.coordinator.provider_name,
                }
            )
            return
        self._send_json({"error": "No encontrado."}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if self.path != "/api/chat":
            self._send_json({"error": "No encontrado."}, HTTPStatus.NOT_FOUND)
            return

        try:
            payload = self._read_json()
            result = self.server.coordinator.handle_message(str(payload.get("message", "")))
        except ValueError as error:
            self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            return
        except json.JSONDecodeError:
            self._send_json({"error": "JSON invalido."}, HTTPStatus.BAD_REQUEST)
            return

        self._send_json(
            {
                "request_id": result.request_id,
                "mode": result.mode,
                "provider": result.provider,
                "reply": result.reply,
            }
        )

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8")
        payload = json.loads(raw_body or "{}")
        if not isinstance(payload, dict):
            raise ValueError("El cuerpo debe ser un objeto JSON.")
        return payload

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
        self.end_headers()
        self.wfile.write(body)


def make_server(settings: Settings) -> JarvisHttpServer:
    provider = build_provider(settings.provider)
    coordinator = Coordinator(provider=provider, mode=settings.mode)
    return JarvisHttpServer((settings.host, settings.port), coordinator)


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
