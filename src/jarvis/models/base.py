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
            raise ValueError("Turno inválido.")


@dataclass(frozen=True)
class ModelRequest:
    request_id: str
    message: str
    turns: tuple[Turn, ...] = ()
    max_tokens: int | None = None
    sampling: dict | None = None
    timeout: float | None = None
    purpose: str = 'chat'
    response_schema: dict | None = None


@dataclass(frozen=True)
class ModelDelta:
    text: str = ""
    finish_reason: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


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

    def count_tokens(self, turns: tuple[Turn, ...], request_id: str, deadline: float) -> int:
        raise NotImplementedError

    def stream(self, request: ModelRequest):
        raise NotImplementedError

    def cancel(self, request_id: str):
        raise NotImplementedError
