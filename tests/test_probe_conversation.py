import importlib.util
from pathlib import Path
import tempfile
import threading
import unittest
from jarvis.config import Settings
from jarvis.interfaces.http import make_server
from auth_helpers import bootstrap, PASSWORD

spec = importlib.util.spec_from_file_location("probe_conversation", Path(__file__).parents[1] / "scripts/probe_conversation.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class ProbeTest(unittest.TestCase):
    def test_metrics_separate_headers_content_and_completion_without_text(self):
        with tempfile.TemporaryDirectory() as directory:
            bootstrap(directory)
            token = Path(directory) / "token"
            token.write_text("a" * 48)
            server = make_server(Settings("127.0.0.1", 0, "fake-test", "test", "ERROR",
                                          state_dir=directory, admin_token_file=str(token)))
            base = f"http://127.0.0.1:{server.server_port}"
            server.public_origin = base
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result = probe.probe(base, "admin", PASSWORD)
                self.assertLessEqual(result["http_headers_seconds"], result["chat_first_content_seconds"])
                self.assertLessEqual(result["chat_first_content_seconds"], result["chat_complete_seconds"])
                self.assertEqual(result["finish_reason"], "stop")
                self.assertIsInstance(result["usage"]["completion_tokens"], int)
                self.assertNotIn("reply", result)
                self.assertNotIn("a" * 48, str(result))
            finally:
                server.shutdown()
                server.server_close()
                thread.join(2)
