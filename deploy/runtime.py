"""Unprivileged supervisor/proxy. It can only terminate its own llama child."""
import hashlib
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import threading


def verify_model(model, lock):
    with model.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != lock["model_sha256"] or model.stat().st_size != lock["model_bytes"]:
        raise ValueError("model_checksum")


class Child:
    def __init__(self, command):
        self.command = command
        self.process = None
        self.lock = threading.Lock()
        self.restarts = 0

    def start(self):
        with self.lock:
            self.process = subprocess.Popen(self.command, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL)

    def restart(self):
        with self.lock:
            self._stop()
            self.restarts += 1
            self.process = subprocess.Popen(self.command, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL)
        print(json.dumps({"event": "runtime_restarted", "count": self.restarts}), flush=True)

    def _stop(self):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=0.5)

    def stop(self):
        with self.lock:
            self._stop()


class RuntimeServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, child, upstream_port=8082, watchdog=122):
        super().__init__(address, Handler)
        self.child = child
        self.upstream_port = upstream_port
        self.watchdog = watchdog
        self.active_id = None
        self.state_lock = threading.Lock()
        self.generation_lock = threading.Lock()

    def cancel(self, request_id):
        with self.state_lock:
            if request_id != self.active_id or self.active_id is None:
                return False
            self.child.restart()
            self.active_id = None
            return True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass

    def do_GET(self):
        if self.path != "/health":
            self.send_json({"error": "not_found"}, 404)
            return
        try:
            connection = HTTPConnection("127.0.0.1", self.server.upstream_port, timeout=1)
            connection.request("GET", "/health")
            response = connection.getresponse()
            ready = response.status == 200
            response.read(4096)
        except (OSError, HTTPException):
            ready = False
        finally:
            connection.close()
        self.send_json({"status": "ok" if ready else "unavailable",
                        "restarts": self.server.child.restarts}, 200 if ready else 503)

    def do_POST(self):
        if self.path not in ("/cancel", "/v1/chat/completions", "/v1/chat/completions/input_tokens"):
            self.send_json({"error": "not_found"}, 404)
            return
        try:
            length = self.headers.get("Content-Length", "")
            if not length.isascii() or not length.isdigit() or len(length) > 8:
                raise ValueError()
            length = int(length)
            if length > 128 * 1024:
                self.send_json({"error": "body_too_large"}, 413)
                return
            self.connection.settimeout(5)
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError()
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise ValueError()
        except (ValueError, OSError):
            self.send_json({"error": "invalid_body"}, 400)
            return
        if self.path == "/cancel":
            self.send_json({"cancelled": self.server.cancel(payload.get("request_id"))})
            return
        # One upstream operation at a time; tokenization cannot race a restart.
        if not self.server.generation_lock.acquire(blocking=False):
            self.send_json({"error": "busy"}, 429)
            return
        request_id = self.headers.get("X-Request-ID") or "token-count"
        timer = None
        connection = HTTPConnection("127.0.0.1", self.server.upstream_port,
                                    timeout=self.server.watchdog)
        try:
            with self.server.state_lock:
                self.server.active_id = request_id
            timer = threading.Timer(self.server.watchdog, self.server.cancel, args=(request_id,))
            timer.daemon = True
            timer.start()
            connection.request("POST", self.path, body, {"Content-Type": "application/json"})
            response = connection.getresponse()
            # Internal proxy deliberately buffers; TTFT is measured on the child itself.
            raw = response.read(256 * 1024 + 1)
            if len(raw) > 256 * 1024:
                self.send_json({"error": "upstream_too_large"}, 502)
                return
            self.send_json(json.loads(raw), response.status)
        except (OSError, ValueError, HTTPException):
            self.send_json({"error": "runtime_unavailable"}, 503)
        finally:
            if timer:
                timer.cancel()
            connection.close()
            with self.server.state_lock:
                if self.server.active_id == request_id:
                    self.server.active_id = None
            self.server.generation_lock.release()


def main():
    lock = json.loads(Path("/app/config/local-cpu-lock.json").read_text())
    model = Path("/models") / lock["model_file"]
    command = ["/opt/llama/llama-server", "-m", str(model), "--host", "127.0.0.1",
               "--port", "8082", "-t", os.getenv("LLAMA_THREADS", "4"),
               "-c", "2048", "-np", "1", "-ngl", "0", "--no-ui",
               "--no-context-shift", "--cache-ram", "0", "--no-agent",
               "--no-ui-mcp-proxy", "--alias", "qwen2.5-1.5b-instruct-q4_k_m"]
    child = Child(command)
    try:
        verify_model(model, lock)
        child.start()
        print(json.dumps({"event": "runtime_started", "commit": lock["llama_commit"]}), flush=True)
    except (OSError, ValueError):
        print(json.dumps({"event": "model_unavailable"}), flush=True)
    server = RuntimeServer(("0.0.0.0", 8081), child)
    try:
        server.serve_forever()
    finally:
        child.stop()
        server.server_close()


if __name__ == "__main__":
    main()
