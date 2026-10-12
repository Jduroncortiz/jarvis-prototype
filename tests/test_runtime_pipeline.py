from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import threading
import time
import unittest

from jarvis.models.base import ModelRequest
from jarvis.models.local import LocalProvider
from jarvis.models.errors import ModelTimeout

spec = importlib.util.spec_from_file_location("runtime_pipeline", Path(__file__).parents[1] / "deploy/runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class ChildMock:
    def __init__(self):
        self.restarts = 0
        self.release = threading.Event()

    def snapshot(self):
        return {"running": True, "generation": self.restarts, "restarts": self.restarts}

    def connect(self, connection):
        connection.connect()
        return self.restarts

    def restart(self, expected_generation):
        self.restarts += 1
        self.release.set()


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass

    def do_GET(self):
        self.respond({"status": "ok"})

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.path.endswith("input_tokens"):
            self.respond({"input_tokens": 25})
            return
        if self.server.block:
            self.server.child.release.wait(3)
        self.respond({"choices": [{"message": {"content": "Hola"}, "finish_reason": "stop"}],
                      "usage": {"prompt_tokens": 25, "completion_tokens": 1}})


class RuntimePipelineTest(unittest.TestCase):
    def test_deadline_cancel_restart_and_recovery_over_http(self):
        child = ChildMock()
        upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        upstream.daemon_threads = True
        upstream.child, upstream.block = child, True
        proxy = runtime.RuntimeServer(("127.0.0.1", 0), child, upstream.server_port)
        threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in (upstream, proxy)]
        for thread in threads:
            thread.start()
        try:
            provider = LocalProvider(.15, "127.0.0.1", proxy.server_port)
            with self.assertRaises(ModelTimeout):
                provider.generate(ModelRequest("first", "Hola"))
            self.assertEqual(child.restarts, 1)
            self.assertTrue(child.release.is_set())
            deadline = time.monotonic() + 1
            while proxy.generation_lock.locked() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertFalse(proxy.generation_lock.locked())
            upstream.block = False
            self.assertTrue(provider.ready())
            self.assertEqual(provider.generate(ModelRequest("second", "Hola")).text, "Hola")
            self.assertEqual(child.restarts, 1)
        finally:
            for server in (proxy, upstream):
                server.shutdown()
                server.server_close()
            for thread in threads:
                thread.join(2)
