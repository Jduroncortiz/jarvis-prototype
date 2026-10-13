from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import hashlib
import json
from pathlib import Path
import threading
import time
from types import SimpleNamespace
import unittest

from jarvis.models.base import ModelRequest, Turn
from jarvis.models.local import LocalProvider
from jarvis.models.profiles import load_profile

spec = importlib.util.spec_from_file_location("stream_runtime", Path(__file__).parents[1] / "deploy/runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class StreamUpstream(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        payload = {"status": "ok"} if self.path == "/health" else {
            "chat_template": "fixture", "model_alias": load_profile().alias,
            "default_generation_settings": {"n_ctx": 2048}}
        self.json(payload)

    def json(self, payload):
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith("input_tokens"):
            self.server.turns = body["messages"]
            self.json({"input_tokens": 30})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        def send(payload):
            self.wfile.write(("data: " + json.dumps(payload) + "\n\n").encode())
            self.wfile.flush()
        alias = load_profile().alias
        send({"model": alias, "choices": [{"delta": {"content": "Primera"}, "finish_reason": None}]})
        self.server.release.wait(3)
        send({"model": alias, "choices": [{"delta": {"content": " parte"}, "finish_reason": "length"}]})
        send({"model": alias, "choices": [], "usage": {"prompt_tokens": 30, "completion_tokens": 200}})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()
        self.close_connection = True


class StreamPipelineTest(unittest.TestCase):
    def test_progressive_stream_real_tokenization_roles_and_cancel_route(self):
        release = threading.Event()
        upstream = ThreadingHTTPServer(("127.0.0.1", 0), StreamUpstream)
        upstream.release = release
        upstream.daemon_threads = True
        class Child:
            generation = 0
            def snapshot(self):
                return {"running": True, "state": "loading", "generation": self.generation}
            def mark_ready(self, generation):
                return self.generation == generation
            def connect(self, connection):
                connection.connect()
                return self.generation
            def restart(self, generation):
                self.generation += 1
                release.set()
                return True
        child = Child()
        p = load_profile()
        profile = SimpleNamespace(summary=p.summary, alias=p.alias, payload=p.payload,
                                  output_tokens=128, max_output_tokens=1536, context_tokens=2048,
                                  template_sha256=hashlib.sha256(b"fixture").hexdigest())
        proxy = runtime.RuntimeServer(("127.0.0.1", 0), child, upstream.server_port, profile=profile)
        servers = (upstream, proxy)
        threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in servers]
        for thread in threads:
            thread.start()
        try:
            provider = LocalProvider(3, "127.0.0.1", proxy.server_port)
            stream = provider.stream(ModelRequest("stream-id", "Otro", (Turn("user", "Ana"), Turn("assistant", "Hola"), Turn("user", "Otro")), 700))
            first = next(stream)
            self.assertEqual(first.text, "Primera")
            self.assertFalse(release.is_set())  # First delta arrived BEFORE completion.
            self.assertEqual([t["role"] for t in upstream.turns], ["system", "user", "assistant", "user"])
            provider.cancel("stream-id")
            self.assertTrue(release.is_set())
            self.assertEqual(child.generation, 1)
            rest = list(stream)
            self.assertEqual(rest[-1].completion_tokens, 200)
            self.assertEqual(rest[-1].finish_reason, "length")
        finally:
            release.set()
            for server in servers:
                server.shutdown()
                server.server_close()
            for thread in threads:
                thread.join(2)
