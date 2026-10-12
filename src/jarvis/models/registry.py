from jarvis.models.base import ModelProvider
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.models.local import LocalProvider
from jarvis.models.profiles import DEFAULT_PROFILE


def build_provider(provider_name: str, timeout: float = 120, profile_id: str = DEFAULT_PROFILE) -> ModelProvider:
    if provider_name == "fake-test":
        return FakeDeterministicProvider()
    if provider_name == "llama-cpp-local":
        return LocalProvider(timeout=timeout, profile_id=profile_id)
    raise ValueError(
        f"Proveedor de modelos no soportado: {provider_name}. "
        "Proveedores disponibles: fake-test y llama-cpp-local."
    )
