import unittest
from unittest.mock import patch

from jarvis.config import load_settings

from jarvis.core.coordinator import Coordinator
from jarvis.models.fake import FakeDeterministicProvider


class CoordinatorTest(unittest.TestCase):
    def test_returns_provider_reply_with_request_id(self) -> None:
        coordinator = Coordinator(FakeDeterministicProvider(), mode="test")

        result = coordinator.handle_message("Hola")

        self.assertEqual(result.mode, "test")
        self.assertIn("proveedor ficticio", result.provider)
        self.assertIn("Hola", result.reply)
        self.assertTrue(result.request_id)

    def test_rejects_empty_message(self) -> None:
        coordinator = Coordinator(FakeDeterministicProvider(), mode="test")

        with self.assertRaises(ValueError):
            coordinator.handle_message("   ")

    def test_rejects_non_string_messages(self) -> None:
        coordinator = Coordinator(FakeDeterministicProvider(), mode="test")
        for value in (None, 1, True, False, [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                coordinator.handle_message(value)

    def test_direct_execution_defaults_to_loopback(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(load_settings().host, "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
