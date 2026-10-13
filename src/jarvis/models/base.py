from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProviderCapabilities:
    context_tokens: int
    max_output_tokens: int
    streaming: bool
    native_tools: bool = False
    sampling: tuple[str, ...] = ("temperature", "top_p", "top_k", "min_p", "seed")


@dataclass(frozen=True)
class Turn:
    role: str
    content: str

    def __post_init__(self):
        if self.role not in ("user", "assistant") or not isinstance(self.content, str):
            raise ValueError("Turno invalido.")


@dataclass(frozen=True)
class ModelRequest:
    request_id: str
    message: str
    turns: tuple[Turn, ...] = ()
    max_tokens: int | None = None
    sampling: dict | None = None


@dataclass(frozen=True)
class ModelResponse:
    provider: str
    text: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    finish_reason: str | None = None


class ModelProvider(Protocol):
    @property
    def capabilities(self) -> ProviderCapabilities:
        raise NotImplementedError

    @property
    def name(self) -> str:
        raise NotImplementedError

    def generate(self, request: ModelRequest) -> ModelResponse:
        raise NotImplementedError
