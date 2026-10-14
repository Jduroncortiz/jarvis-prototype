"""Only this component has Internet egress; key differs from runtime control."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from pathlib import Path
import threading
from jarvis.tools.web import lookup, WebError
from jarvis.tools.execution import Engine


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never URLs, queries, page contents or keys.

    def send_json(self, payload, status=200):
        raw = json.dumps(payload, ensure_ascii=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.send_json({"status": "ok"} if self.path == "/health" else {"error": "not_found"},
                       200 if self.path == "/health" else 404)

    def do_POST(self):
        key = self.headers.get("X-Jarvis-Key", "")
        if not key.isascii() or not hmac.compare_digest(key, self.server.key):
            self.close_connection = True
            self.send_json({"error": "unauthorized"}, 403)
            return
        if self.path not in ('/query', '/execute', '/cancel'):
            self.close_connection = True
            self.send_json({"error": "not_found"}, 404)
            return
        needs_slot = self.path != '/cancel'
        if needs_slot and not self.server.slot.acquire(blocking=False):
            self.close_connection = True
            self.send_json({"error": "tools_busy"}, 429)
            return
        status = 200
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit()
                    or len(lengths[0]) > 8 or self.headers.get("Transfer-Encoding") is not None):
                raise WebError("invalid_length")
            size = int(lengths[0])
            if size > 4096:
                self.close_connection = True
                raise WebError("body_too_large")
            self.connection.settimeout(5)
            body = self.rfile.read(size)
            if len(body) != size:
                raise WebError("incomplete_body")
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise WebError("invalid_payload")
            if self.path == '/execute':
                result = self.server.engine.execute(payload)
            elif self.path == '/cancel':
                if set(payload) != {'partition', 'request_id'}:
                    raise WebError('invalid_payload')
                result = self.server.engine.cancel(payload)
            else:
                if set(payload) - {'query', 'url', 'seconds'}:
                    raise WebError('invalid_payload')
                result = lookup(payload.get('query'), payload.get('url'), payload.get('seconds', 20))
        except (ValueError, OSError, RecursionError) as error:
            self.close_connection = True
            category = str(error) if isinstance(error, WebError) else "invalid_body_or_network"
            result = {"found": [], "read": [], "errors": [category], "error": "Consulta web no disponible."}
            status = 413 if category == "body_too_large" else 400
        finally:
            if needs_slot:
                self.server.slot.release()
        # A slow/disconnected client must not retain the single outgoing-tool slot.
        try:
            self.send_json(result, status)
        except OSError:
            pass


def main():
    key = Path(os.environ["JARVIS_TOOLS_TOKEN_FILE"]).read_text(encoding="ascii").strip()
    if len(key) < 32 or not key.isalnum():
        raise ValueError("Clave tools inválida.")
    server = ThreadingHTTPServer(("0.0.0.0", 8090), Handler)
    server.daemon_threads = True
    server.key, server.slot = key, threading.Lock()
    server.engine = Engine()
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
