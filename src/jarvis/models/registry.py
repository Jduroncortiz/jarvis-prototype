from jarvis.models.base import ModelProvider
from jarvis.models.fake import FakeDeterministicProvider


def build_provider(provider_name: str) -> ModelProvider:
    if provider_name == "fake-test":
        return FakeDeterministicProvider()
    raise ValueError(
        f"Proveedor de modelos no soportado: {provider_name}. "
        "En esta entrega solo existe fake-test."
    )
