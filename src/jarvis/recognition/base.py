from dataclasses import dataclass, field
from typing import Protocol


class RecognitionError(Exception):
    def __init__(self, code, status=503, metrics=None):
        super().__init__(code)
        self.code, self.status = code, status
        self.metrics = metrics or {}


@dataclass(frozen=True)
class Transcript:
    text: str
    seconds: float
    audio_seconds: float
    metrics: dict = field(default_factory=dict)


class RecognitionProvider(Protocol):
    def transcribe(self, audio: bytes, deadline: float, check, cancelled) -> Transcript: ...
