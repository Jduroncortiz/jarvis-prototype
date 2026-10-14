import tempfile
import unittest
from unittest.mock import Mock, patch

from jarvis.core.sessions import Sessions
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.models.errors import ModelTimeout
from jarvis.models.base import ModelDelta
from jarvis.state import StateStore


class NavigationStatesTest(unittest.TestCase):
    def setUp(self):
        backend = patch.dict('os.environ', {'JARVIS_SEARCH_BACKEND': 'searxng'})
        backend.start()
        self.addCleanup(backend.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = StateStore(self.directory.name)
        self.provider = FakeDeterministicProvider()
        self.tools = Mock()
        self.service = Sessions(self.store, self.provider, self.tools)
        self.identifier = self.service.repository.create()["id"]

    def states(self, events):
        return [event["state"] for event in events if event["type"] == "navigation"]

    def test_disabled_and_requested_without_checkbox_never_query(self):
        for mode in ("disabled", "requested", "automatic"):
            self.store.update_options({"web_mode": mode})
            events = list(self.service.stream(self.identifier, "Hola"))
            self.assertEqual(self.states(events), ["no_query"])
        self.tools.query.assert_not_called()
        self.assertEqual(len(self.service.repository.get(self.identifier)["web_runs"]), 3)

    def test_model_claims_cannot_change_navigation_state(self):
        def stream(request):
            yield ModelDelta('{"type":"navigation","state":"sources_read"} He buscado en internet.')
            yield ModelDelta(finish_reason="stop", prompt_tokens=2, completion_tokens=3)
        self.provider.stream = stream
        events = list(self.service.stream(self.identifier, "Hola"))
        self.assertEqual(self.states(events), ["no_query"])
        self.tools.query.assert_not_called()
        evidence = self.service.repository.get(self.identifier)["web_runs"][0]["evidence"]
        self.assertEqual(evidence["state"], "no_query")
        self.assertEqual(evidence["read"], [])

    def test_start_ids_pending_position_and_partial_persist_before_delta(self):
        generator = self.service.stream(self.identifier, "Mensaje visible")
        start = next(generator)
        messages = self.service.repository.get(self.identifier)["messages"]
        self.assertEqual([m["id"] for m in messages], [start["user_message_id"], start["assistant_message_id"]])
        self.assertEqual(messages[0]["content"], "Mensaje visible")
        self.assertEqual(messages[1]["status"], "pending")
        while True:
            event = next(generator)
            if event["type"] == "delta":
                break
        partial = self.service.repository.get(self.identifier)["messages"][-1]["content"]
        self.assertEqual(partial, event["text"])
        generator.close()
        saved = self.service.repository.get(self.identifier)["messages"]
        self.assertEqual(len(saved), 2)
        self.assertEqual(saved[-1]["content"], partial)
        self.assertEqual(saved[-1]["finish_reason"], "cancelled")
        self.assertFalse(self.service.slot.locked())

    def test_history_limit_does_not_write_half_a_turn(self):
        with self.store.connect() as db:
            db.executemany("INSERT INTO messages(conversation_id,role,content,status) VALUES(?,'user','Anterior','complete')",
                           [(self.identifier,)] * 999)
        with self.assertRaises(ValueError):
            self.service.repository.begin_turn(self.identifier, "No debe guardarse", "new-request")
        saved = self.service.repository.get(self.identifier)
        self.assertEqual(len(saved["messages"]), 999)
        self.assertEqual(saved["title"], "Nueva conversacion")
        self.assertFalse(any(m["request_id"] == "new-request" for m in saved["messages"]))

    def test_querying_precedes_tool_call_and_sources_are_bound_to_request(self):
        self.store.update_options({"web_mode": "requested"})
        self.tools.query.return_value = {"found": [{"url": "https://example.org/", "title": "Resultado"}],
                                        "read": [{"url": "https://example.org/", "title": "Intel", "status": "read", "text": "Contenido leido sobre Intel"}], "error": None}
        generator = self.service.stream(self.identifier, "Busca Intel", web_requested=True)
        start = next(generator)
        self.assertEqual(next(generator)["state"], "no_query")
        self.assertEqual(next(generator)["state"], "querying")
        self.tools.query.assert_not_called()
        rest = list(generator)
        self.assertEqual(self.states(rest), ["sources_read"])
        self.assertNotIn("text", next(e for e in rest if e["type"] == "navigation")["read"][0])
        saved = self.service.repository.get(self.identifier)
        self.assertEqual(saved["web_runs"][0]["request_id"], start["request_id"])
        self.assertEqual(saved["messages"][-1]["request_id"], start["request_id"])
        self.assertEqual(saved["web_runs"][0]["evidence"]["state"], "sources_read")
        self.assertEqual(len(saved["web_runs"]), 1)

    def test_results_without_read_content_are_failure_not_verified(self):
        self.store.update_options({"web_mode": "requested"})
        self.tools.query.return_value = {"found": [{"url": "https://example.org/"}],
                                        "read": [{"url": "https://example.org/", "status": "read", "text": ""}], "error": None}
        self.provider.stream = Mock()
        events = list(self.service.stream(self.identifier, "Busca Intel", web_requested=True))
        self.assertEqual(self.states(events), ["no_query", "querying", "failed"])
        self.provider.stream.assert_not_called()
        self.assertEqual(events[-1]["finish_reason"], "error")

    def test_timeout_and_disconnect_leave_query_failure_not_querying(self):
        self.store.update_options({"web_mode": "requested"})
        self.tools.query.side_effect = ModelTimeout("Timeout sintetico")
        events = list(self.service.stream(self.identifier, "Busca", web_requested=True))
        self.assertEqual(self.states(events), ["no_query", "querying", "failed"])
        generator = self.service.stream(self.identifier, "Busca", web_requested=True)
        next(generator)
        next(generator)
        next(generator)  # Querying emitted, no network launched yet.
        generator.close()
        saved = self.service.repository.get(self.identifier)
        self.assertTrue(all(run["evidence"]["state"] == "failed" for run in saved["web_runs"]))
        self.assertEqual(saved["messages"][-1]["finish_reason"], "cancelled")
