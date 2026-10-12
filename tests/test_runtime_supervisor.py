import importlib.util
import hashlib
from pathlib import Path
import subprocess
import unittest
import tempfile
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("runtime", Path(__file__).parents[1] / "deploy/runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class SupervisorTest(unittest.TestCase):
    def test_model_missing_or_wrong_checksum_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.gguf"
            lock = {"model_sha256": hashlib.sha256(b"test").hexdigest(), "model_bytes": 4}
            with self.assertRaises(FileNotFoundError):
                runtime.verify_model(path, lock)
            path.write_bytes(b"test")
            runtime.verify_model(path, lock)
            path.write_bytes(b"evil")
            with self.assertRaises(ValueError):
                runtime.verify_model(path, lock)

    def test_cancel_only_matching_active_request(self):
        child = Mock()
        server = runtime.RuntimeServer(("127.0.0.1", 0), child)
        try:
            server.active_id = "current"
            self.assertFalse(server.cancel("previous"))
            child.restart.assert_not_called()
            self.assertTrue(server.cancel("current"))
            child.restart.assert_called_once()
            self.assertIsNone(server.active_id)
            self.assertFalse(server.cancel("current"))
        finally:
            server.server_close()

    def test_restart_terminates_and_reaps_only_own_process(self):
        first, second = Mock(), Mock()
        first.wait.side_effect = [subprocess.TimeoutExpired("child", .5), 0]
        with patch.object(runtime.subprocess, "Popen", side_effect=[first, second]):
            child = runtime.Child(["fixed-binary", "fixed-model"])
            child.start()
            child.restart()
        first.terminate.assert_called_once()
        first.kill.assert_called_once()
        self.assertEqual(first.wait.call_count, 2)
        self.assertIs(child.process, second)
        self.assertEqual(child.restarts, 1)
