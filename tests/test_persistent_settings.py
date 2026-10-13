import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from jarvis.config import Settings
from jarvis.interfaces.http import make_server
from jarvis.models.control import ModelControl, saved_profile
from jarvis.models.profiles import load_profile
from jarvis.state import StateStore
from auth_helpers import bootstrap, headers as auth_headers


class SettingsTest(unittest.TestCase):
    def test_persists_and_rejects_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            store = StateStore(directory)
            store.update_options({"manual_tokens": 700, "length_mode": "manual"})
            self.assertEqual(StateStore(directory).options()["manual_tokens"], 700)
            for values in ({"timeout": 121}, {"timeout": True}, {"manual_tokens": None},
                           {"temperature": float("nan")}, {"unknown": 1}, {"web_mode": "cloud"}):
                with self.assertRaises(ValueError):
                    store.update_options(values)
            self.assertEqual(store.options()["manual_tokens"], 700)

    def test_api_authorization_origin_and_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            bootstrap(directory)
            token = Path(directory) / "token"
            token.write_text("a" * 48)
            server = make_server(Settings("127.0.0.1", 0, "fake-test", "test", "ERROR",
                                          state_dir=directory, admin_token_file=str(token)))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                authorized = auth_headers(server)
                for cookie, origin, expected in (("", "http://jarvis.home", 401),
                                              (authorized["Cookie"], "http://evil.test", 403),
                                              (authorized["Cookie"], None, 403),
                                              (authorized["Cookie"], "http://jarvis.home", 200)):
                    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                    headers = {**authorized, "Cookie": cookie}
                    headers.pop("Origin")
                    if origin:
                        headers["Origin"] = origin
                    body = '{"manual_tokens":700}'
                    headers["Content-Length"] = str(len(body))
                    # For denied headers, don't race sending unread body against TCP close.
                    connection.request("POST", "/api/settings", body if expected == 200 else None, headers)
                    response = connection.getresponse()
                    self.assertEqual(response.status, expected)
                    response.read()
                    connection.close()
                self.assertEqual(StateStore(directory).options()["manual_tokens"], 700)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(2)


class ControlTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.profile = load_profile()
        self.child = Mock(process=None)
        self.child.start.return_value = True
        self.server = SimpleNamespace(child=self.child, profile=self.profile,
                                      generation_lock=threading.Lock(), upstream_port=8082)
        self.factory = Mock(side_effect=lambda p: Mock(process=None, start=Mock(return_value=True)))
        self.control = ModelControl(self.server, self.factory, self.directory.name,
                                    self.directory.name, 6144, activation_timeout=.01)

    def run_activation(self, verify_error=None, wait_errors=None):
        with patch("jarvis.models.control.verify_artifact", side_effect=verify_error), \
             patch.object(self.control, "_wait", side_effect=wait_errors):
            self.control.activate(self.profile.id)
            self.control.worker.join(3)
            self.assertFalse(self.control.worker.is_alive())

    def test_invalid_artifact_does_not_stop_or_launch(self):
        self.run_activation(ValueError("checksum"))
        self.child.stop.assert_not_called()
        self.factory.assert_not_called()
        self.assertEqual(self.control.operation["stage"], "rejected")

    def test_success_saved_for_restart(self):
        self.run_activation()
        self.assertEqual(self.control.operation["stage"], "ready")
        self.assertEqual(saved_profile(self.directory.name, "bad"), self.profile.id)
        self.child.stop.assert_called_once()

    def test_failed_activation_rolls_back_once(self):
        self.run_activation(wait_errors=[TimeoutError(), None])
        self.assertEqual(self.factory.call_count, 2)
        self.assertEqual(self.control.operation["stage"], "rolled_back")

    def test_failed_rollback_unavailable(self):
        self.run_activation(wait_errors=[RuntimeError(), RuntimeError()])
        self.assertEqual(self.control.operation["stage"], "unavailable")
        self.assertFalse(self.server.generation_lock.locked())

    def test_busy_and_budget_do_not_launch(self):
        self.server.generation_lock.acquire()
        with self.assertRaises(BlockingIOError):
            self.control.activate(self.profile.id)
        self.server.generation_lock.release()
        self.control.memory_mib = 1
        with self.assertRaises(ValueError):
            self.control.activate(self.profile.id)
        self.factory.assert_not_called()

    def test_never_launches_if_old_child_survives_stop(self):
        self.child.process = object()
        self.run_activation()
        self.factory.assert_not_called()
        self.assertEqual(self.control.operation["stage"], "unavailable")
