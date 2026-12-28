from dataclasses import dataclass
import os
from jarvis.models.profiles import DEFAULT_PROFILE


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    provider: str
    mode: str
    log_level: str
    model_timeout: float = 120
    model_profile: str = DEFAULT_PROFILE
    state_dir: str | None = None
    admin_token_file: str | None = None
    public_origin: str = "http://jarvis.home"
    tools_token_file: str | None = None
    voice_token_file: str | None = None


def load_settings() -> Settings:
    return Settings(
        host=os.getenv("JARVIS_HOST", "127.0.0.1"),
        port=int(os.getenv("JARVIS_PORT", "8080")),
        provider=os.getenv("JARVIS_MODEL_PROVIDER", "fake-test"),
        mode=os.getenv("JARVIS_MODE", "test"),
        log_level=os.getenv("JARVIS_LOG_LEVEL", "INFO"),
        model_timeout=float(os.getenv("JARVIS_MODEL_TIMEOUT", "120")),
        model_profile=os.getenv("JARVIS_MODEL_PROFILE", DEFAULT_PROFILE),
        state_dir=os.getenv("JARVIS_STATE_DIR"),
        admin_token_file=os.getenv("JARVIS_ADMIN_TOKEN_FILE"),
        public_origin=os.getenv("JARVIS_PUBLIC_ORIGIN", "http://jarvis.home"),
        tools_token_file=os.getenv("JARVIS_TOOLS_TOKEN_FILE"),
        voice_token_file=os.getenv("JARVIS_VOICE_TOKEN_FILE"),
    )
