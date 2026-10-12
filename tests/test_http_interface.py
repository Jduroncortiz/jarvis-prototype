import json
from email.message import Message
from http import HTTPStatus
from http.client import HTTPResponse
import socket
import threading
import unittest
from urllib import request
from urllib.error import HTTPError
from unittest.mock import Mock, patch

from jarvis.config import Settings
from jarvis.interfaces.http import JarvisRequestHandler, MAX_BODY_BYTES, make_server
from jarvis.models.errors import ModelUnavailable, ModelTimeout, ModelBusy, ModelError, ModelContextExceeded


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

    def test_local_model_errors_are_controlled(self):
        for error in (ModelUnavailable("no disponible"), ModelTimeout("timeout"),
                      ModelBusy("ocupado"), ModelError("malformado"), ModelContextExceeded("contexto")):
            with self.subTest(error=error), patch.object(self.server.coordinator, "handle_message", side_effect=error):
                req = request.Request(f"{self.base_url}/api/chat", data=b'{"message":"Hola"}')
                with self.assertRaises(HTTPError) as caught:
                    request.urlopen(req, timeout=2)
                self.assertEqual(caught.exception.code, error.status)
                self.assertEqual(json.loads(caught.exception.read())["code"], error.code)
                caught.exception.close()

    def test_readiness_distinct_from_liveness(self):
        with patch.object(self.server.coordinator, "ready", return_value=False):
            with self.assertRaises(HTTPError) as caught:
                request.urlopen(f"{self.base_url}/ready", timeout=2)
            self.assertEqual(caught.exception.code, 503)
            caught.exception.close()
            with request.urlopen(f"{self.base_url}/health", timeout=2) as response:
                self.assertEqual(response.status, 200)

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

    def test_invalid_messages_and_bodies(self) -> None:
        bodies = [json.dumps({"message": value}).encode() for value in
                  (None, 42, True, False, [], {}, "", " \t\n")]
        bodies += [b"{}", b"[]", b"null", b"{", b'{"message":"\xff"}']
        for body in bodies:
            with self.subTest(body=body):
                req = request.Request(f"{self.base_url}/api/chat", data=body,
                                      headers={"Content-Type": "application/json"})
                with self.assertRaises(HTTPError) as caught:
                    request.urlopen(req, timeout=2)
                self.assertEqual(caught.exception.code, 400)
                self.assertIsInstance(json.loads(caught.exception.read())["error"], str)
                caught.exception.close()

    def raw_post(self, length: str, body: bytes, *, finish: bool = True) -> tuple[int, dict]:
        with socket.create_connection(self.server.server_address, timeout=2) as connection:
            connection.sendall(
                f"POST /api/chat HTTP/1.0\r\nContent-Length: {length}\r\n\r\n".encode() + body
            )
            if finish:
                connection.shutdown(socket.SHUT_WR)
            response = HTTPResponse(connection)
            response.begin()
            return response.status, json.loads(response.read())

    def test_rejected_lengths_return_controlled_errors(self) -> None:
        for length, status in (("-1", 400), ("abc", 400), ("1.5", 400),
                               ("+1", 400), (str(MAX_BODY_BYTES + 1), 413)):
            with self.subTest(length=length):
                actual, payload = self.raw_post(length, b"", finish=False)
                self.assertEqual(actual, status)
                self.assertIn("error", payload)

    def test_incomplete_body(self) -> None:
        status, payload = self.raw_post("100", b"{}")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "Cuerpo incompleto.")

    def test_body_read_timeout(self) -> None:
        with patch("jarvis.interfaces.http.BODY_READ_TIMEOUT_SECONDS", 0.05):
            status, payload = self.raw_post("100", b"{", finish=False)
        self.assertEqual(status, 408)
        self.assertEqual(payload["error"], "Tiempo de lectura agotado.")

    def test_exact_body_limit_is_accepted(self) -> None:
        body = b'{"message":"Hola"}'
        body += b" " * (MAX_BODY_BYTES - len(body))
        status, payload = self.raw_post(str(len(body)), body)
        self.assertEqual(status, 200)
        self.assertIn("Hola", payload["reply"])


class BodyLengthGuardTest(unittest.TestCase):
    def test_rejected_lengths_never_read_body(self) -> None:
        cases = [([], 400), (["-1"], 400), (["abc"], 400), (["1.5"], 400),
                 (["+1"], 400), ([""], 400), (["1", "1"], 400),
                 ([str(MAX_BODY_BYTES + 1)], 413), (["9" * 5000], 413)]
        for lengths, status in cases:
            with self.subTest(lengths=lengths):
                handler = object.__new__(JarvisRequestHandler)
                handler.path = "/api/chat"
                handler.headers = Message()
                for length in lengths:
                    handler.headers.add_header("Content-Length", length)
                handler.rfile = Mock()
                handler.connection = Mock()
                handler.server = Mock()
                handler._send_json = Mock()
                handler.do_POST()
                handler.rfile.read.assert_not_called()
                handler.connection.settimeout.assert_not_called()
                handler.server.coordinator.handle_message.assert_not_called()
                self.assertEqual(handler._send_json.call_args.args[1], HTTPStatus(status))


if __name__ == "__main__":
    unittest.main()
