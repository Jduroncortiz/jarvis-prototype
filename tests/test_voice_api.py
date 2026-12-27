import json
import os
import sys
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis.core.coordinator import Coordinator
from jarvis.interfaces.account_http import AccountRequestHandler
from jarvis.interfaces.http import JarvisHttpServer
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.interfaces.voice_api import _load_voice_token


class _StubAuth:
    ready = True


class VoiceApiTest(unittest.TestCase):
    def test_missing_secret_file_does_not_fall_back_to_environment_token(self):
        class NoToken:
            voice_token = None

        old_file = os.environ.get("JARVIS_VOICE_TOKEN_FILE")
        old_token = os.environ.get("JARVIS_VOICE_TOKEN")
        try:
            os.environ["JARVIS_VOICE_TOKEN_FILE"] = str(Path(__file__).with_name("missing-voice-token"))
            os.environ["JARVIS_VOICE_TOKEN"] = "unexpected-fallback"
            self.assertEqual(_load_voice_token(NoToken()), "")
        finally:
            if old_file is None:
                os.environ.pop("JARVIS_VOICE_TOKEN_FILE", None)
            else:
                os.environ["JARVIS_VOICE_TOKEN_FILE"] = old_file
            if old_token is None:
                os.environ.pop("JARVIS_VOICE_TOKEN", None)
            else:
                os.environ["JARVIS_VOICE_TOKEN"] = old_token

    def setUp(self) -> None:
        self.provider = FakeDeterministicProvider()
        self.coord = Coordinator(self.provider, mode="test")
        self.server = JarvisHttpServer(("127.0.0.1", 0), self.coord, AccountRequestHandler)
        self.server.public_origin = "http://127.0.0.1"
        self.server.auth = _StubAuth()
        self.server.voice_token = "voice-test-secret-token"
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def _req(self, method: str, path: str, body: dict | None = None, token: str | None = None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(payload))
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        return resp.status, data

    def test_fail_closed_when_disabled_or_unauthorized(self):
        status, data = self._req("GET", "/api/v1/voice/capabilities")
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "invalid_voice_token")

        status, data = self._req("POST", "/api/v1/voice/query", {"request_id": "r1", "client_id": "c1", "text": "hola"}, token="wrong")
        self.assertEqual(status, 401)

        self.server.voice_token = ""
        os.environ.pop("JARVIS_VOICE_TOKEN", None)
        os.environ.pop("JARVIS_VOICE_TOKEN_FILE", None)
        status, data = self._req("GET", "/api/v1/voice/capabilities", token="voice-test-secret-token")
        self.assertEqual(status, 503)
        self.assertEqual(data["error"], "voice_api_disabled")

    def test_capabilities_query_continuity_duplicate_and_isolation(self):
        status, caps = self._req("GET", "/api/v1/voice/capabilities", token="voice-test-secret-token")
        self.assertEqual(status, 200)
        self.assertTrue(caps["ok"])
        self.assertTrue(caps["capabilities"]["multi_turn"])
        self.assertFalse(caps["capabilities"]["home_control"])

        status, r1 = self._req(
            "POST",
            "/api/v1/voice/query",
            {"request_id": "req-1", "client_id": "hv-main", "text": "Hola Jarvis"},
            token="voice-test-secret-token",
        )
        self.assertEqual(status, 200)
        self.assertTrue(r1["ok"])
        self.assertFalse(r1["duplicate"])
        conv_id = r1["conversation_id"]
        self.assertTrue(bool(r1["reply"]))
        self.assertNotIn("voice-test-secret-token", json.dumps(r1))

        # Duplicate request_id with identical text returns cached response.
        status, r1_dup = self._req(
            "POST",
            "/api/v1/voice/query",
            {"request_id": "req-1", "client_id": "hv-main", "text": "Hola Jarvis"},
            token="voice-test-secret-token",
        )
        self.assertEqual(status, 200)
        self.assertTrue(r1_dup["duplicate"])
        self.assertEqual(r1_dup["conversation_id"], conv_id)

        # Reusing request_id with conflicting text must return 409.
        status, conflict = self._req(
            "POST",
            "/api/v1/voice/query",
            {"request_id": "req-1", "client_id": "hv-main", "text": "Texto diferente"},
            token="voice-test-secret-token",
        )
        self.assertEqual(status, 409)
        self.assertEqual(conflict["error"], "request_id_conflict")

        status, conflict = self._req(
            "POST", "/api/v1/voice/query",
            {"request_id": "req-1", "client_id": "hv-main", "text": "Hola Jarvis", "context": "different context"},
            token="voice-test-secret-token",
        )
        self.assertEqual(status, 409)
        self.assertEqual(conflict["error"], "request_id_conflict")

        # Busy semaphore must reject concurrent inference with 429.
        state = self.server._voice_api_state
        state.inference_sem.acquire()
        try:
            status, busy = self._req(
                "POST",
                "/api/v1/voice/query",
                {"request_id": "req-busy", "client_id": "hv-main", "text": "otra pregunta"},
                token="voice-test-secret-token",
            )
            self.assertEqual(status, 429)
            self.assertEqual(busy["error"], "voice_api_busy")
        finally:
            state.inference_sem.release()

        # Cross-client access to another client's conversation must fail 403.
        status, denied = self._req(
            "POST",
            "/api/v1/voice/query",
            {"request_id": "req-2", "client_id": "other-client", "conversation_id": conv_id, "text": "hola"},
            token="voice-test-secret-token",
        )
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"], "conversation_forbidden")

        # Browser endpoint still requires session cookie/CSRF/Origin.
        status, _ = self._req("POST", "/api/chat", {"message": "hola"}, token="voice-test-secret-token")
        self.assertIn(status, (401, 403))

    def test_validation_rejects_empty_and_oversized_text(self):
        status, data = self._req(
            "POST",
            "/api/v1/voice/query",
            {"request_id": "r-empty", "client_id": "c1", "text": "   "},
            token="voice-test-secret-token",
        )
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "empty_text")

        status, data = self._req(
            "POST",
            "/api/v1/voice/query",
            {"request_id": "r-big", "client_id": "c1", "text": "a" * 5000},
            token="voice-test-secret-token",
        )
        self.assertEqual(status, 413)
        self.assertEqual(data["error"], "text_too_large")


if __name__ == "__main__":
    unittest.main()
