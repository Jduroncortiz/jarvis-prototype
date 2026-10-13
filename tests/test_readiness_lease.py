"""Leases and late probes with controlled HTTP and synthetic children, no GGUF."""
import hashlib
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from auth_helpers import bootstrap, headers
from jarvis.config import Settings
from jarvis.interfaces.http import make_server
from jarvis.models.control import ModelControl, ready_profile
from jarvis.models.local import LocalProvider
from jarvis.models.profiles import load_profile
from jarvis.security import AccessPolicy

spec = importlib.util.spec_from_file_location("lease_runtime", Path(__file__).parents[1] / "deploy/runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class Child:
    def __init__(self):
        self.generation = 1
        self.lock = threading.Lock()
        self.restart = Mock()
        self.stop = Mock()

    def snapshot(self):
        with self.lock:
            # Deliberately stale raw readiness: control must never trust it.
            return {"generation": self.generation, "running": True, "state": "ready"}


class LeaseTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.profile, self.child, self.now = load_profile(), Child(), 100.
        self.server = SimpleNamespace(child=self.child, profile=self.profile,
                                      generation_lock=threading.Lock(), upstream_port=8082)
        self.control = ModelControl(self.server, Mock(), self.directory.name, self.directory.name, 6144,
                                    clock=lambda: self.now, confirmation_ttl=5, probe_interval=.01)
        self.addCleanup(self.control.close)

    def probe(self, success):
        with patch("jarvis.models.control.ready_profile", return_value=success):
            return self.control.probe_once()

    def test_ready_failure_live_process_recovery_and_historical_identity(self):
        self.assertTrue(self.probe(True))
        self.now += 1
        self.assertFalse(self.probe(False))
        failed = self.control.status()
        self.assertEqual(failed["runtime"]["state"], "unavailable")
        self.assertEqual(failed["readiness"]["status"], "unavailable")
        self.assertEqual(failed["readiness"]["confirmation_age_seconds"], 1)
        self.assertIsNone(failed["active_profile"])
        self.assertEqual(failed["last_confirmed_profile"], self.profile.summary())
        self.assertTrue(failed["runtime"]["running"])
        self.assertTrue(self.probe(True))
        self.assertEqual(self.control.view()["runtime"]["state"], "ready")
        self.child.restart.assert_not_called()
        self.child.stop.assert_not_called()

    def test_expiry_without_another_probe_never_retains_ready(self):
        self.probe(True)
        self.now += 5
        with patch("jarvis.models.control.ready_profile") as network:
            stale = self.control.status()
            network.assert_not_called()
        self.assertEqual(stale["readiness"]["status"], "unknown")
        self.assertEqual(stale["readiness"]["reason"], "confirmation_expired")
        self.assertEqual(stale["readiness"]["probe_age_seconds"], 5)
        self.assertEqual(stale["runtime"]["state"], "unknown")
        self.assertIsNone(stale["active"])
        self.assertEqual(stale["last_confirmed_profile"], self.profile.summary())

    def test_observer_records_a_negative_probe_not_only_successes(self):
        count = 0
        def probe(*args):
            nonlocal count
            count += 1
            if count == 2:
                self.control.shutdown.set()
            return count == 1
        with patch("jarvis.models.control.ready_profile", side_effect=probe):
            self.control.start_observer()
            self.control.observer.join(2)
        self.assertFalse(self.control.observer.is_alive())
        self.assertEqual(count, 2)
        self.assertEqual(self.control.view()["readiness"]["status"], "unavailable")
        self.assertEqual(self.control.view()["last_confirmed_profile"], self.profile.summary())

    def test_late_success_or_failure_cannot_update_replaced_or_cancelled_generation(self):
        for replacing in (True, False):
            for success in (True, False):
                with self.subTest(replacing=replacing, success=success):
                    self.probe(True)
                    entered, release = threading.Event(), threading.Event()
                    def slow(*args):
                        entered.set()
                        release.wait(3)
                        return success
                    with patch("jarvis.models.control.ready_profile", side_effect=slow):
                        worker = threading.Thread(target=self.control.probe_once)
                        worker.start()
                        self.assertTrue(entered.wait(1))
                        try:
                            with self.server.identity_lock:
                                if replacing:
                                    self.server.child = Child()  # Same numerical generation, new identity.
                                else:
                                    with self.server.child.lock:
                                        self.server.child.generation += 1  # Cancellation on the same object.
                            current = self.server.child
                            # A newer, already validated result must survive either late result.
                            self.control.confirm(current, self.profile, current.generation)
                            before = self.control.view()
                        finally:
                            release.set()
                            worker.join(2)
                        self.assertFalse(worker.is_alive())
                    before["readiness"]["probe_in_flight"] = False  # Worker has finished, identity/result unchanged.
                    self.assertEqual(self.control.view(), before)

    def test_busy_expiry_and_probe_delay_do_not_restart_or_claim_a_crash(self):
        self.probe(True)
        self.server.generation_lock.acquire()
        try:
            self.assertEqual(self.control.view()["runtime"]["state"], "busy")
            self.now += 6
            with patch("jarvis.models.control.ready_profile") as network:
                self.assertFalse(self.control.probe_once())
                network.assert_not_called()
            self.assertEqual(self.control.view()["readiness"]["status"], "unknown")
            self.assertEqual(self.control.view()["runtime"]["state"], "busy")
        finally:
            self.server.generation_lock.release()
        def delayed(*args):
            self.server.generation_lock.acquire()  # Inference begins while a probe is in flight.
            return False
        try:
            with patch("jarvis.models.control.ready_profile", side_effect=delayed):
                self.control.probe_once()
            view = self.control.view()
            self.assertEqual(view["readiness"]["status"], "unknown")
            self.assertEqual(view["readiness"]["reason"], "probe_failed_while_busy")
            self.assertEqual(view["runtime"]["state"], "busy")
        finally:
            self.server.generation_lock.release()
        self.assertTrue(self.probe(True))
        self.child.restart.assert_not_called()
        self.child.stop.assert_not_called()

    def test_polling_does_not_wait_for_probe_loading_or_inference(self):
        entered, release = threading.Event(), threading.Event()
        def slow(*args):
            entered.set()
            release.wait(3)
            return True
        with patch("jarvis.models.control.ready_profile", side_effect=slow):
            worker = threading.Thread(target=self.control.probe_once)
            worker.start()
            self.assertTrue(entered.wait(1))
            try:
                self.server.generation_lock.acquire()
                for operation in (None, {"id": "test", "target": self.profile.id, "stage": "loading"}):
                    self.control.operation = operation
                    began = time.monotonic()
                    for _ in range(100):
                        view = self.control.status()
                    # Explicit test tolerance, not an i7 latency benchmark.
                    self.assertLess(time.monotonic() - began, .5)
                    self.assertEqual(view["runtime"]["state"], "busy" if operation is None else "loading")
                    self.assertTrue(view["readiness"]["probe_in_flight"])
            finally:
                self.server.generation_lock.release()
                release.set()
                worker.join(2)
            self.assertFalse(worker.is_alive())

    def test_http_control_health_ready_and_settings_share_the_same_lease(self):
        token = Path(self.directory.name) / "key"
        token.write_text("a" * 48)
        proxy = runtime.RuntimeServer(("127.0.0.1", 0), self.child, profile=self.profile)
        proxy.access = AccessPolicy(str(token), "http://jarvis.home")
        proxy.control = self.control
        self.control.server = proxy
        bootstrap(self.directory.name)
        web = make_server(Settings("127.0.0.1", 0, "fake-test", "test", "ERROR", state_dir=self.directory.name))
        provider = LocalProvider(host="127.0.0.1", port=proxy.server_port)
        provider.dynamic_profiles, provider.control_key = True, "a" * 48
        web.coordinator._provider = web.sessions.provider = provider
        threads = [threading.Thread(target=s.serve_forever) for s in (proxy, web)]
        for thread in threads:
            thread.start()
        authorized = headers(web)
        def get(server, path, extra=None):
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            try:
                connection.request("GET", path, headers=extra or {})
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()
        try:
            for success, advance, expected in ((True, 0, "ready"), (False, 1, "unavailable"),
                                               (True, 1, "ready"), (None, 5, "unknown"), (True, 1, "ready")):
                self.now += advance
                if success is not None:
                    self.probe(success)
                with patch("jarvis.models.control.ready_profile") as network:
                    control = get(proxy, "/control", {"X-Jarvis-Key": "a" * 48})[1]
                    health_code, health = get(proxy, "/health")
                    web_code, web_health = get(web, "/health")
                    ready_code, ready = get(web, "/ready")
                    settings_code, settings = get(web, "/api/settings", authorized)
                    network.assert_not_called()
                for payload in (health, web_health, ready, settings):
                    self.assertEqual(payload["readiness"], control["readiness"])
                self.assertEqual(health_code, 200 if expected == "ready" else 503)
                self.assertEqual(ready_code, 200 if expected == "ready" else 503)
                self.assertEqual((web_code, settings_code), (200, 200))  # App liveness / authenticated settings.
                self.assertEqual(web_health["provider_status"], expected)
                self.assertEqual(settings["runtime"]["state"], expected)
                self.assertEqual(web_health["profile"], control["active_profile"])
                self.assertEqual(settings["last_confirmed_profile"], self.profile.summary())
            proxy.generation_lock.acquire()
            try:
                self.assertEqual(get(proxy, "/health")[0], 200)  # Fresh healthy but occupied.
                code, data = get(web, "/ready")
                self.assertEqual((code, data["status"]), (503, "busy"))
                self.assertEqual(data["readiness"]["status"], "ready")
                self.assertEqual(get(web, "/api/settings", authorized)[1]["runtime"]["state"], "busy")
            finally:
                proxy.generation_lock.release()
        finally:
            for server in (web, proxy):
                server.shutdown()
                server.server_close()
            for thread in threads:
                thread.join(2)
                self.assertFalse(thread.is_alive())

    def test_probe_requires_health_alias_template_and_context_to_recover(self):
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                data = {"status": "ok"} if self.path == "/health" else self.server.props
                raw = json.dumps(data).encode()
                self.send_response(self.server.health if self.path == "/health" else 200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        server.health = 200
        valid = {"chat_template": "fixture", "model_alias": self.profile.alias,
                 "default_generation_settings": {"n_ctx": self.profile.context_tokens}}
        profile = SimpleNamespace(template_sha256=hashlib.sha256(b"fixture").hexdigest(),
                                  alias=self.profile.alias, context_tokens=self.profile.context_tokens)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            for change in ({"model_alias": "wrong"}, {"chat_template": "wrong"},
                           {"default_generation_settings": {"n_ctx": 1}}, {}):
                server.props = {**valid, **change}
                self.assertEqual(ready_profile(server.server_port, profile), not bool(change))
            server.health = 503
            self.assertFalse(ready_profile(server.server_port, profile))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)
