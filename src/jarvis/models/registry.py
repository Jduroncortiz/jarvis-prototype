from jarvis.models.base import ModelProvider
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.models.local import LocalProvider


def build_provider(provider_name: str, timeout: float = 120) -> ModelProvider:
    if provider_name == "fake-test":
        return FakeDeterministicProvider()
    if provider_name == "llama-cpp-local":
        return LocalProvider(timeout=timeout)
    raise ValueError(
        f"Proveedor de modelos no soportado: {provider_name}. "
        "Proveedores disponibles: fake-test y llama-cpp-local."
    )
