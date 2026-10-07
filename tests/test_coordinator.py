import unittest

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


if __name__ == "__main__":
    unittest.main()
