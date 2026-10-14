from datetime import datetime, timezone
import importlib.resources
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from jarvis.auth import AuthStore, AuthError
from jarvis.conversations import ConversationNotFound
from jarvis.core.coordinator import Coordinator
from jarvis.core.sessions import Sessions
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.state import StateStore
from jarvis.tools.clock import ClockTool
from jarvis.tools.relevance import assess


class ClockRelevanceTest(unittest.TestCase):
    def test_brussels_winter_summer_iana_and_real_clock(self):
        for month, hour, offset in ((1, "13:00:00", "+01:00"), (7, "14:00:00", "+02:00")):
            clock = ClockTool(lambda: datetime(2026, month, 15, 12, tzinfo=timezone.utc))
            answer = clock.answer("Hola, que hora es en Bruselas?")
            self.assertIn(hour, answer["reply"])
            self.assertTrue(answer["observed_at"].endswith(offset))
            self.assertEqual(clock.answer("Que fecha y hora es en Europe/Brussels?")["state"], "done")
        before = datetime.now(timezone.utc)
        observed = datetime.fromisoformat(ClockTool().answer("Que hora es en UTC?")["observed_at"])
        self.assertGreaterEqual(observed, before)
        self.assertLessEqual(observed, datetime.now(timezone.utc))

    def test_ambiguous_unknown_invalid_and_non_clock(self):
        for message in ("Que hora es?", "Que hora es en Santiago?", "Que hora es en Atlantis?",
                        "Que hora es en Bruselas y Madrid?", "Que hora es en Europe/Invented?", "Que hora es en ../etc/passwd?"):
            self.assertEqual(ClockTool().answer(message)["state"], "clarification")
        self.assertIsNone(ClockTool().answer("Explica la historia de los relojes de Bruselas"))

    def test_timezone_wheel_and_docker_build_assertions(self):
        self.assertTrue(importlib.resources.files("tzdata.zoneinfo").joinpath("Europe/Brussels").is_file())
        dockerfile = Path("deploy/Dockerfile").read_text()
        self.assertIn('PYTHONTZPATH=""', dockerfile)
        self.assertIn("requirements.tools-local.txt", dockerfile)
        self.assertIn("total_seconds()==7200", dockerfile)

    def service(self):
        backend = patch.dict('os.environ', {'JARVIS_SEARCH_BACKEND': 'searxng'})
        backend.start()
        self.addCleanup(backend.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = StateStore(temporary.name)
        provider = Mock(wraps=FakeDeterministicProvider())
        provider.capabilities = FakeDeterministicProvider.capabilities
        tools = Mock()
        return Sessions(store, provider, tools), store, provider, tools

    def test_stream_clock_and_clarification_make_zero_web_or_model_calls(self):
        service, store, provider, tools = self.service()
        store.update_options({"web_mode": "requested"})
        identifier = service.repository.create()["id"]
        for message in ("Hola, que hora es en Bruselas?", "Que hora es en Santiago?"):
            events = list(service.stream(identifier, message, web_requested=True))
            self.assertEqual(events[-1]["finish_reason"], "stop")
            self.assertIsNone(events[-1]["usage"])
        provider.assert_not_called()
        self.assertEqual(provider.mock_calls, [])
        tools.query.assert_not_called()
        saved = service.repository.get(identifier)
        self.assertEqual(saved["web_runs"][0]["evidence"]["local_tool"]["zone"], "Europe/Brussels")
        self.assertEqual(saved["web_runs"][1]["evidence"]["local_tool"]["state"], "clarification")
        self.assertEqual(len(Sessions(store, provider, tools).repository.get(identifier)["messages"]), 4)

    def test_legacy_coordinator_clock_has_no_provider_calls(self):
        provider = Mock()
        coordinator = Coordinator(provider, "test")
        result = coordinator.handle_message("Que hora es en Bruselas?", options={"timeout": 120})
        self.assertEqual(result.mode, "local-tool")
        self.assertIn("Europe/Brussels", result.reply)
        self.assertEqual(provider.mock_calls, [])

    def test_live_prices_missing_capability_without_wikipedia_or_model(self):
        service, store, provider, tools = self.service()
        identifier = service.repository.create()["id"]
        store.update_options({"web_mode": "automatic"})
        events = list(service.stream(identifier, "Busca tarifas de vuelos hoy", web_requested=True))
        self.assertIn("No dispongo", next(e for e in events if e["type"] == "delta")["text"])
        self.assertEqual(provider.mock_calls, [])
        tools.query.assert_not_called()

    def test_irrelevant_reads_retained_but_never_sent_to_model(self):
        service, store, provider, tools = self.service()
        identifier = service.repository.create()["id"]
        store.update_options({"web_mode": "requested"})
        tools.query.return_value = {"found": [], "read": [
            {"url": "https://example.org/cugnot", "title": "Cugnot", "text": "Ingeniero frances", "status": "read"}], "error": None}
        events = list(service.stream(identifier, "Busca Intel Core", web_requested=True))
        self.assertEqual(events[-1]["finish_reason"], "error")
        provider.stream.assert_not_called()
        provider.count_tokens.assert_not_called()
        navigation = next(e for e in events if e.get("state") == "no_relevant_sources")
        self.assertEqual(len(navigation["read"]), 1)
        self.assertEqual(navigation["relevant"], [])
        self.assertEqual(len(navigation["discarded"]), 1)
        self.assertNotIn("text", navigation["discarded"][0])
        persisted = Sessions(store, provider, tools).repository.get(identifier)["web_runs"][0]["evidence"]
        self.assertFalse(persisted["sufficient"])
        self.assertEqual(persisted["discarded"][0]["discard_reason"], "lexical_mismatch")

    def test_relevant_encyclopedia_and_partial_coverage_not_claim_verification(self):
        source = {"url": "https://example.org/intel", "title": "Intel Core", "text": "Intel Core es una familia de procesadores", "status": "read"}
        evidence = assess("Busca Intel Core", {"read": [source], "found": [], "error": None})
        self.assertEqual(evidence["relevant"], [source])
        self.assertFalse(evidence["sufficient"])
        self.assertEqual(assess("Busca Marte planetas", {"read": [source]})["relevant"], [])

    def test_owned_clock_history_preferences_and_discarded_sources_are_private(self):
        service, store, provider, tools = self.service()
        auth = AuthStore(store)
        auth.bootstrap("admin", "synthetic-password-2026")
        auth.create_user("alice", "synthetic-password-2026")
        auth.create_user("bob", "synthetic-password-2026")
        users = {u["username"]: u["id"] for u in auth.users()}
        service.auth = auth
        identifier = service.owned(users["alice"]).create()["id"]
        list(service.stream(identifier, "Que hora es en Bruselas?", owner=users["alice"]))
        for other in ("bob", "admin"):
            self.assertEqual(service.owned(users[other]).list(), [])
            with self.assertRaises(ConversationNotFound):
                service.owned(users[other]).get(identifier)
            denied = service.stream(identifier, "Que hora es en UTC?", owner=users[other])
            with self.assertRaises(ConversationNotFound):
                next(denied)
        self.assertEqual(provider.mock_calls, [])
