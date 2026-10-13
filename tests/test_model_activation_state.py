"""No model/GPU: barriers exercise slow verification, lost ACK and restart."""
import importlib.util
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from jarvis.models.control import ModelControl
from jarvis.models.local import LocalProvider
from jarvis.models.profiles import load_profile

spec = importlib.util.spec_from_file_location("activation_runtime", Path(__file__).parents[1] / "deploy/runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class ActivationStateTest(unittest.TestCase):
    def test_snapshot_during_slow_checksum_does_not_take_lifecycle_lock(self):
        entered, release = threading.Event(), threading.Event()
        child = runtime.Child(["fixture"], Path("fixture"), {})
        def verify(*args):
            entered.set()
            release.wait(3)
            raise ValueError("fixture")
        with patch.object(runtime, "verify_model", side_effect=verify), patch.object(runtime.subprocess, "Popen") as spawn:
            worker = threading.Thread(target=child.start)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                start = time.monotonic()
                results = [child.snapshot() for _ in range(100)]
                self.assertLess(time.monotonic() - start, .25)
                self.assertTrue(all(s["state"] == "verifying" for s in results))
            finally:
                release.set()
                worker.join(2)
            spawn.assert_not_called()
            self.assertFalse(worker.is_alive())

    def test_async_ack_concurrent_poll_lost_response_retry_and_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = load_profile()
            child = Mock(process=None)
            child.snapshot.return_value = {"generation": 1, "state": "ready", "running": True}
            child.mark_ready.return_value = True
            server = SimpleNamespace(child=child, profile=profile, generation_lock=threading.Lock())
            factory = Mock(return_value=child)
            control = ModelControl(server, factory, directory, directory, 6144)
            identifier = str(uuid4())
            entered, release = threading.Event(), threading.Event()
            def verify(*args):
                entered.set()
                release.wait(3)
            with patch("jarvis.models.control.verify_artifact", side_effect=verify), patch.object(control, "_wait"):
                started = time.monotonic()
                ack = control.activate(profile.id, identifier)
                self.assertLess(time.monotonic() - started, .25)
                self.assertEqual(ack["id"], identifier)
                self.assertTrue(entered.wait(1))
                try:
                    polls = []
                    threads = [threading.Thread(target=lambda: polls.append(control.status())) for _ in range(12)]
                    for thread in threads:
                        thread.start()
                    for thread in threads:
                        thread.join(.5)
                        self.assertFalse(thread.is_alive())
                    self.assertTrue(all(p["runtime"]["state"] == "loading" for p in polls))
                    self.assertEqual(control.activate(profile.id, identifier)["id"], identifier)
                    with self.assertRaises(BlockingIOError):
                        control.activate(profile.id)
                    restarted = ModelControl(server, factory, directory, directory, 6144)
                    self.assertEqual(restarted.activate(profile.id, identifier)["stage"], "interrupted")
                    self.assertIsNone(restarted.worker)
                finally:
                    release.set()
                    control.worker.join(2)
                factory.assert_called_once()
                self.assertEqual(control.activate(profile.id, identifier)["stage"], "ready")
                self.assertFalse(server.generation_lock.locked())

    def test_active_is_confirmed_for_current_generation_and_adapter_syncs(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = load_profile("qwen35-4b-hauhaucs-q4km")
            child = Mock()
            child.mark_ready.return_value = True
            child.snapshot.return_value = {"generation": 1, "state": "ready", "running": True}
            server = SimpleNamespace(child=child, profile=profile, generation_lock=threading.Lock())
            control = ModelControl(server, Mock(), directory, directory, 6144)
            self.assertIsNone(control.status()["active"])
            self.assertTrue(control.confirm(child, profile, 1))
            status = control.status()
            self.assertEqual(status["active"], profile.id)
            provider = LocalProvider()
            provider.dynamic_profiles = True
            with patch.object(provider, "_json", return_value=status):
                provider.control_status()
            self.assertEqual(provider.profile.id, profile.id)
            self.assertEqual(provider.availability, "ready")
            server.generation_lock.acquire()
            self.assertEqual(control.status()["runtime"]["state"], "busy")
            server.generation_lock.release()
            child.snapshot.return_value = {"generation": 2, "state": "loading", "running": True}
            self.assertIsNone(control.status()["active"])

    def test_loading_wait_is_not_status_work_and_confirms_on_readiness(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = load_profile()
            child = Mock(process=None)
            child.snapshot.return_value = {"generation": 1, "state": "loading", "running": True}
            child.mark_ready.side_effect = lambda gen: child.snapshot.return_value.update(state="ready") or True
            server = SimpleNamespace(child=child, profile=profile, generation_lock=threading.Lock(), upstream_port=8082)
            control = ModelControl(server, Mock(), directory, directory, 6144, activation_timeout=2)
            entered, release = threading.Event(), threading.Event()
            def probe(*args):
                entered.set()
                release.wait(2)
                return True
            with patch("jarvis.models.control.ready_profile", side_effect=probe):
                worker = threading.Thread(target=control._wait, args=(profile,))
                worker.start()
                self.assertTrue(entered.wait(1))
                started = time.monotonic()
                self.assertIsNone(control.status()["active"])
                self.assertLess(time.monotonic() - started, .25)
                release.set()
                worker.join(2)
                self.assertEqual(control.status()["active"], profile.id)
