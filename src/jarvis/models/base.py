from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ModelRequest:
    request_id: str
    message: str


@dataclass(frozen=True)
class ModelResponse:
    provider: str
    text: str


class ModelProvider(Protocol):
    @property
    def name(self) -> str:
        raise NotImplementedError

    def generate(self, request: ModelRequest) -> ModelResponse:
        raise NotImplementedError
