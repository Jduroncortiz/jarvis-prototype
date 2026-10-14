from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from jarvis.config import Settings
from jarvis.core.sessions import Sessions
from jarvis.interfaces.http import make_server
from jarvis.models.base import ModelDelta, ProviderCapabilities
from jarvis.models.errors import ModelBusy, ModelTimeout
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.state import StateStore
from auth_helpers import bootstrap, headers as auth_headers


class RecordingProvider(FakeDeterministicProvider):
    def __init__(self):
        self.requests = []
        self.cancelled = []

    def stream(self, request):
        self.requests.append(request)
        yield ModelDelta("recuerdo " + request.turns[0].content)
        yield ModelDelta(finish_reason="stop", prompt_tokens=20, completion_tokens=200)

    def cancel(self, identifier):
        self.cancelled.append(identifier)
        return True


class ConversationsTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = StateStore(self.directory.name)
        self.provider = RecordingProvider()
        self.service = Sessions(self.store, self.provider)
        self.repository = self.service.repository

    def send(self, identifier, message="Hola"):
        return list(self.service.stream(identifier, message))

    def test_history_roles_and_isolation(self):
        first, second = self.repository.create()["id"], self.repository.create()["id"]
        self.send(first, "Me llamo Ana")
        self.send(second, "Me llamo Luis")
        self.send(first, "Como me llamo?")
        self.assertEqual([t.role for t in self.provider.requests[-1].turns], ["user", "assistant", "user"])
        self.assertIn("Ana", self.provider.requests[-1].turns[0].content)
        self.assertNotIn("Luis", str(self.provider.requests[-1].turns))
        self.assertGreater(self.provider.requests[-1].max_tokens, 128)
        restarted = Sessions(StateStore(self.directory.name), RecordingProvider())
        self.assertEqual(len(restarted.repository.get(first)["messages"]), 4)

    def test_extractive_summary_preserves_original_and_trace(self):
        identifier = self.repository.create()["id"]
        for n in range(10):
            self.repository.append(identifier, "user" if n % 2 == 0 else "assistant", f"dato{n} " * 180)
        events = self.send(identifier, "Ultimo mensaje")
        notice = next(e for e in events if e["type"] == "context")
        self.assertTrue(notice["lossy"])
        after = self.repository.get(identifier)
        self.assertEqual(after["messages"][0]["content"], "dato0 " * 180)
        self.assertEqual(after["summaries"][0]["covered"], notice["covered"])
        self.assertEqual(self.provider.requests[-1].turns[0].role, "user")

    def test_recent_only_failure_strategy_is_visible(self):
        identifier = self.repository.create()["id"]
        self.repository.append(identifier, "user", "a " * 2100)
        original_count = self.provider.count_tokens
        self.provider.count_tokens = lambda turns, *args: 2000 if len(turns) > 1 else original_count(turns, *args)
        events = self.send(identifier, "Nuevo")
        self.assertEqual(next(e for e in events if e["type"] == "context")["strategy"], "recent_only")
        self.assertEqual(len(self.repository.get(identifier)["messages"]), 3)

    def test_context_exceeded_is_controlled_and_original_remains(self):
        identifier = self.repository.create()["id"]
        self.provider.capabilities = ProviderCapabilities(1024, 512, True)
        events = self.send(identifier, "w " * 1700)
        self.assertEqual(events[-1]["finish_reason"], "error")
        self.assertEqual(events[-1]["code"], "context_exceeded")
        messages = self.repository.get(identifier)["messages"]
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[-1]["finish_reason"], "error")

    def test_transport_guard_summarizes_before_oversized_tokenizer_request(self):
        identifier = self.repository.create()["id"]
        for n in range(70):
            self.repository.append(identifier, "user" if n % 2 == 0 else "assistant", "x" * 1000)
        original = self.provider.count_tokens
        sizes = []
        def count(turns, *args):
            sizes.append(sum(len(t.content.encode()) for t in turns))
            return original(turns, *args)
        self.provider.count_tokens = count
        events = self.send(identifier, "Nuevo turno")
        self.assertTrue(any(e["type"] == "context" for e in events))
        self.assertTrue(all(size <= 48000 for size in sizes))
        self.assertEqual(self.repository.get(identifier)["messages"][0]["content"], "x" * 1000)

    def test_message_size_limit_and_response_size_cleanup(self):
        identifier = self.repository.create()["id"]
        with self.assertRaises(ValueError):
            self.send(identifier, "x" * 4097)
        self.assertFalse(self.service.slot.locked())
        self.assertEqual(self.repository.get(identifier)["messages"], [])
        # A real provider stream is a closable generator.
        def stream(request):
            yield ModelDelta("x" * 16385)
        self.provider.stream = stream
        events = self.send(identifier, "Hola")
        self.assertEqual(events[-1]["finish_reason"], "error")
        self.assertFalse(self.service.slot.locked())

    def test_cancel_busy_and_generator_disconnect_cleanup(self):
        identifier = self.repository.create()["id"]
        generator = self.service.stream(identifier, "Hola")
        start = next(generator)
        with self.assertRaises(ModelBusy):
            next(self.service.stream(identifier, "Concurrente"))
        with self.assertRaises(ModelBusy):
            self.service.delete(identifier)
        self.assertTrue(self.service.cancel(start["request_id"]))
        self.assertEqual(list(generator)[-1]["finish_reason"], "cancelled")
        self.assertFalse(self.service.slot.locked())
        generator = self.service.stream(identifier, "Otro")
        next(generator)
        generator.close()
        self.assertFalse(self.service.slot.locked())

    def test_partial_timeout_persists_and_restart_marks_interrupted(self):
        identifier = self.repository.create()["id"]
        def stream(request):
            yield ModelDelta("parcial")
            raise ModelTimeout("timeout")
        self.provider.stream = stream
        events = self.send(identifier)
        self.assertEqual(events[-1]["finish_reason"], "timeout")
        self.assertEqual(self.repository.get(identifier)["messages"][-1]["content"], "parcial")
        self.repository.append(identifier, "assistant", "en curso", "pending")
        restarted = Sessions(self.store, self.provider)
        self.assertEqual(restarted.repository.get(identifier)["messages"][-1]["status"], "interrupted")

    def test_continuation_and_conversation_options(self):
        identifier = self.repository.create()["id"]
        self.repository.append(identifier, "user", "Desarrolla")
        assistant = self.repository.append(identifier, "assistant", "primera parte")
        self.repository.response(assistant, "primera parte", "complete", "length")
        self.repository.update_options(identifier, {"length_mode": "manual", "manual_tokens": 600})
        list(self.service.stream(identifier, None, True))
        request = self.provider.requests[-1]
        self.assertIn("primera parte", str(request.turns))
        self.assertEqual(request.max_tokens, 600)
        self.assertEqual(self.store.options()["length_mode"], "auto")
        self.assertEqual(self.repository.reset_options(identifier)["options"], {})

    def test_sse_reaches_http_and_unauthorized_cannot_read(self):
        bootstrap(self.directory.name)
        token = Path(self.directory.name) / "token"
        token.write_text("a" * 48)
        server = make_server(Settings("127.0.0.1", 0, "fake-test", "test", "ERROR",
                                      state_dir=self.directory.name, admin_token_file=str(token)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            headers = auth_headers(server)
            owner = server.auth.users()[0]["id"]
            identifier = server.sessions.owned(owner).create()["id"]
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            conn.request("GET", "/api/conversations/" + identifier, headers={"Host": "jarvis.home"})
            r = conn.getresponse()
            self.assertEqual(r.status, 401)
            r.read()
            conn.close()
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            conn.request("POST", f"/api/conversations/{identifier}/stream", json.dumps({"message": "Hola"}),
                         headers)
            r = conn.getresponse()
            self.assertEqual(r.status, 200)
            self.assertTrue(r.getheader("Content-Type").startswith("text/event-stream"))
            events = [json.loads(line[6:]) for line in r.read().splitlines() if line.startswith(b"data: ")]
            self.assertEqual(events[0]["type"], "start")
            self.assertTrue(any(e["type"] == "delta" for e in events))
            self.assertEqual(events[-1]["finish_reason"], "stop")
            conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)
