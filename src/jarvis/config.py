from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    provider: str
    mode: str
    log_level: str
    model_timeout: float = 120


def load_settings() -> Settings:
    return Settings(
        host=os.getenv("JARVIS_HOST", "127.0.0.1"),
        port=int(os.getenv("JARVIS_PORT", "8080")),
        provider=os.getenv("JARVIS_MODEL_PROVIDER", "fake-test"),
        mode=os.getenv("JARVIS_MODE", "test"),
        log_level=os.getenv("JARVIS_LOG_LEVEL", "INFO"),
        model_timeout=float(os.getenv("JARVIS_MODEL_TIMEOUT", "120")),
    )
