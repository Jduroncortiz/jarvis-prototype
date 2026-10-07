import json
import threading
import unittest
from urllib import request
from urllib.error import HTTPError

from jarvis.config import Settings
from jarvis.interfaces.http import make_server


class HttpInterfaceTest(unittest.TestCase):
    def setUp(self) -> None:
        settings = Settings(
            host="127.0.0.1",
            port=0,
            provider="fake-test",
            mode="test",
            log_level="CRITICAL",
        )
        self.server = make_server(settings)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()

    def test_health_endpoint(self) -> None:
        with request.urlopen(f"{self.base_url}/health", timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["mode"], "test")
        self.assertIn("modo de prueba", payload["provider"])

    def test_chat_endpoint(self) -> None:
        req = request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps({"message": "Hola Jarvis"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with request.urlopen(req, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["mode"], "test")
        self.assertIn("Modo de prueba", payload["reply"])
        self.assertIn("Hola Jarvis", payload["reply"])
        self.assertTrue(payload["request_id"])

    def test_chat_rejects_empty_message(self) -> None:
        req = request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps({"message": " "}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with self.assertRaises(HTTPError) as error:
            request.urlopen(req, timeout=2)

        self.assertEqual(error.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
