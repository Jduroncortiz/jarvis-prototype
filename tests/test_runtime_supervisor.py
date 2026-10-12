import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import sys
import time
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("runtime", Path(__file__).parents[1] / "deploy/runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


def process():
    child = Mock(pid=123, stdout=io.BytesIO(b""), returncode=None)
    child.poll.side_effect = lambda: child.returncode
    child.terminate.side_effect = lambda: setattr(child, "returncode", -15)
    child.kill.side_effect = lambda: setattr(child, "returncode", -9)
    child.wait.side_effect = lambda **kwargs: child.returncode
    return child


class SupervisorTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.model = Path(self.directory.name) / "model.gguf"
        self.model.write_bytes(b"test")
        self.model_lock = {"model_sha256": hashlib.sha256(b"test").hexdigest(), "model_bytes": 4}
        self.now = 0
        self.child = runtime.Child(["binary"], self.model, self.model_lock, clock=lambda: self.now)
        event_patch = patch.object(self.child, "_event")
        self.events = event_patch.start()
        self.addCleanup(event_patch.stop)

    def test_startup_rejects_wrong_size_without_popen(self):
        self.model.write_bytes(b"short")
        with patch.object(runtime.subprocess, "Popen") as popen:
            self.assertFalse(self.child.start())
            popen.assert_not_called()
        self.assertEqual(self.child.snapshot()["state"], "unavailable")

    def test_altered_or_deleted_model_before_reload_never_launches(self):
        for action in ("alter", "delete"):
            with self.subTest(action=action):
                self.model.write_bytes(b"test")
                child = runtime.Child(["binary"], self.model, self.model_lock, clock=lambda: self.now)
                with patch.object(runtime.subprocess, "Popen", return_value=process()) as popen:
                    child.start()
                    if action == "alter":
                        self.model.write_bytes(b"evil")
                    else:
                        self.model.unlink()
                    self.assertFalse(child.restart(child.generation))
                    self.now += 100
                    child.tick()
                    self.assertEqual(popen.call_count, 1)
                self.assertFalse(child.snapshot()["running"])

    def test_watchdog_reload_also_verifies_model(self):
        with patch.object(runtime.subprocess, "Popen", return_value=process()) as popen:
            self.child.start()
            self.model.unlink()
            server = runtime.RuntimeServer(("127.0.0.1", 0), self.child)
            try:
                server.active_id, server.active_generation = "current", self.child.generation
                self.assertTrue(server.cancel("current"))
                self.assertFalse(server.cancel("current"))
                self.assertEqual(popen.call_count, 1)
                self.assertFalse(self.child.snapshot()["running"])
            finally:
                server.server_close()

    def test_unexpected_exit_signal_and_delayed_recovery(self):
        first, second = process(), process()
        with patch.object(runtime.subprocess, "Popen", side_effect=[first, second]) as popen:
            self.child.start()
            first.returncode = -9
            self.child.tick()
            self.events.assert_any_call("runtime_unexpected_exit", exit_code=-9, signal=9)
            self.assertEqual(popen.call_count, 1)
            self.now = 1.99
            self.child.tick()
            self.assertEqual(popen.call_count, 1)
            self.now = 2
            self.child.tick()
            self.assertEqual(popen.call_count, 2)
            self.assertTrue(self.child.snapshot()["running"])

    def test_model_changed_before_crash_recovery_prevents_launch(self):
        first = process()
        with patch.object(runtime.subprocess, "Popen", return_value=first) as popen:
            self.child.start()
            first.returncode = 1
            self.child.tick()
            self.model.write_bytes(b"evil")
            self.now = 2
            self.child.tick()
            self.assertEqual(popen.call_count, 1)
            self.assertIsNone(self.child.retry_at)

    def test_repeated_crashes_exhaust_budget_without_loop(self):
        children = [process() for _ in range(4)]
        with patch.object(runtime.subprocess, "Popen", side_effect=children) as popen:
            self.child.start()
            for child in children:
                child.returncode = 2
                self.child.tick()
                self.now += 2
                self.child.tick()
            for _ in range(20):
                self.now += 100
                self.child.tick()
            self.assertEqual(popen.call_count, 4)
            self.assertEqual(self.child.state, "exhausted")
            self.assertEqual(self.child.recovery_attempts, 3)

    def test_repeated_spawn_failures_are_bounded(self):
        with patch.object(runtime.subprocess, "Popen", side_effect=OSError(2, "missing")) as popen:
            self.child.start()
            for _ in range(10):
                self.now += 2
                self.child.tick()
            self.assertEqual(popen.call_count, 4)
            self.assertEqual(self.child.state, "exhausted")

    def test_cancel_concurrent_with_exit_does_not_double_restart(self):
        first, second = process(), process()
        with patch.object(runtime.subprocess, "Popen", side_effect=[first, second]) as popen:
            self.child.start()
            generation = self.child.generation
            first.returncode = 1
            barrier = threading.Barrier(3)
            def monitor():
                barrier.wait()
                self.child.tick()
            def cancel():
                barrier.wait()
                self.child.restart(generation)
            threads = [threading.Thread(target=monitor), threading.Thread(target=cancel)]
            for thread in threads:
                thread.start()
            barrier.wait()
            for thread in threads:
                thread.join(2)
                self.assertFalse(thread.is_alive())
            self.assertEqual(popen.call_count, 1)
            self.now = 2
            self.child.tick()
            self.assertEqual(popen.call_count, 2)
            self.assertFalse(self.child.restart(generation))
            self.assertEqual(popen.call_count, 2)

    def test_intentional_cancel_is_not_recovered_again(self):
        first, second = process(), process()
        with patch.object(runtime.subprocess, "Popen", side_effect=[first, second]) as popen:
            self.child.start()
            self.assertTrue(self.child.restart(1))
            self.child.tick()
            self.assertEqual(popen.call_count, 2)
            self.assertEqual(self.child.recovery_attempts, 0)
            self.assertFalse(any(c.args[0] == "runtime_unexpected_exit" for c in self.events.call_args_list))

    def test_restart_kills_and_reaps_only_own_process(self):
        first, second = process(), process()
        first.wait.side_effect = [subprocess.TimeoutExpired("child", .5), 0]
        with patch.object(runtime.subprocess, "Popen", side_effect=[first, second]):
            self.child.start()
            self.child.restart(1)
        first.terminate.assert_called_once()
        first.kill.assert_called_once()
        self.assertEqual(first.wait.call_count, 2)
        self.assertIs(self.child.process, second)

    def test_diagnostics_only_emit_fixed_categories(self):
        child = Mock(stdout=io.BytesIO(b"prompt secreto\nerror loading model: respuesta privada\n"))
        with patch("builtins.print") as output:
            self.child._diagnostics(child, 7)
        self.assertEqual(output.call_count, 1)
        record = json.loads(output.call_args.args[0])
        self.assertEqual(record["category"], "model_load_failure")
        self.assertNotIn("privada", output.call_args.args[0])

    def test_monitor_detects_real_process_exits_and_stops_retrying(self):
        child = runtime.Child([sys.executable, "-c", "import sys; sys.exit(7)"],
                              self.model, self.model_lock, retry_limit=2, retry_delay=.05)
        with patch.object(child, "_event") as events:
            child.start()
            child.start_monitor()
            try:
                deadline = time.monotonic() + 5
                while child.snapshot()["state"] != "exhausted" and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertEqual(child.snapshot()["state"], "exhausted")
                self.assertEqual(child.generation, 3)
                events.assert_any_call("runtime_unexpected_exit", exit_code=7, signal=None)
                time.sleep(.2)
                self.assertEqual(child.generation, 3)
            finally:
                child.stop()

    def test_unavailable_model_health_is_503_without_upstream_call(self):
        self.model.unlink()
        with patch.object(runtime.subprocess, "Popen") as popen:
            self.child.start()
            popen.assert_not_called()
        server = runtime.RuntimeServer(("127.0.0.1", 0), self.child)
        try:
            handler = object.__new__(runtime.Handler)
            handler.path, handler.server = "/health", server
            handler.send_json = Mock()
            with patch.object(runtime, "HTTPConnection") as connection:
                handler.do_GET()
                connection.assert_not_called()
            self.assertEqual(handler.send_json.call_args.args[1], 503)
        finally:
            server.server_close()
