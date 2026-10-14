import unittest

from jarvis.models.base import ModelRequest
from jarvis.models.fake import FakeDeterministicProvider


class FakeDeterministicProviderTest(unittest.TestCase):
    def test_response_is_deterministic_and_marked_as_test_mode(self) -> None:
        provider = FakeDeterministicProvider()
        request = ModelRequest(request_id="req-1", message="  Hola   Jarvis  ")

        first = provider.generate(request)
        second = provider.generate(request)

        self.assertEqual(first, second)
        self.assertIn("Modo de prueba", first.text)
        self.assertIn("todavía no es conversación con IA real", first.text)
        self.assertEqual(provider.name, first.provider)


if __name__ == "__main__":
    unittest.main()
