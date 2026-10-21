from dataclasses import dataclass, field
from typing import Protocol


class VoiceError(Exception):
    def __init__(self, code, status=503):
        super().__init__(code)
        self.code, self.status = code, status


@dataclass(frozen=True)
class Audio:
    content: bytes
    synthesis_seconds: float
    duration_seconds: float
    metrics: dict = field(default_factory=dict)
    segment_id: str | None = None


class SpeechProvider(Protocol):
    def synthesize(self, text, deadline, check, cancelled) -> Audio: ...
