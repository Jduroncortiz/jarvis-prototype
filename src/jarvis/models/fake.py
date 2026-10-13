from hashlib import sha256

from jarvis.models.base import ModelRequest, ModelResponse, ProviderCapabilities


class FakeDeterministicProvider:
    """Provider for infrastructure tests; it is not an AI model."""

    capabilities = ProviderCapabilities(2048, 1536, True)

    @property
    def name(self) -> str:
        return "modo de prueba: proveedor ficticio determinista"

    def generate(self, request: ModelRequest) -> ModelResponse:
        normalized = " ".join(request.message.split())
        digest = sha256(normalized.lower().encode("utf-8")).hexdigest()[:12]
        text = (
            "Modo de prueba: proveedor ficticio determinista. "
            "Esta respuesta confirma que la interfaz, el coordinador y el "
            "adaptador de modelos estan conectados; todavia no es conversacion "
            f"con IA real. Mensaje recibido: {normalized!r}. "
            f"Huella local: {digest}."
        )
        return ModelResponse(provider=self.name, text=text)
