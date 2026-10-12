from dataclasses import dataclass
import logging
from uuid import uuid4

from jarvis.models.base import ModelProvider, ModelRequest

LOGGER = logging.getLogger("jarvis.coordinator")


@dataclass(frozen=True)
class ChatResult:
    request_id: str
    mode: str
    provider: str
    reply: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    finish_reason: str | None = None


class Coordinator:
    def __init__(self, provider: ModelProvider, mode: str) -> None:
        self._provider = provider
        self._mode = mode

    @property
    def provider_name(self) -> str:
        return self._provider.name

    @property
    def mode(self) -> str:
        return self._mode

    def ready(self) -> bool:
        check = getattr(self._provider, "ready", None)
        return check() if check else True

    @property
    def provider_status(self) -> str:
        return getattr(self._provider, "availability", "ready")

    @property
    def model_profile(self):
        profile = getattr(self._provider, "profile", None)
        return profile.summary() if profile else None

    def handle_message(self, message: str) -> ChatResult:
        if not isinstance(message, str):
            raise ValueError("El mensaje debe ser una cadena de texto.")
        cleaned_message = message.strip()
        if not cleaned_message:
            raise ValueError("El mensaje no puede estar vacio.")

        request_id = str(uuid4())
        LOGGER.info(
            "chat_request_received",
            extra={"request_id": request_id, "message_length": len(cleaned_message)},
        )

        response = self._provider.generate(
            ModelRequest(request_id=request_id, message=cleaned_message)
        )

        LOGGER.info(
            "chat_response_ready",
            extra={"request_id": request_id, "provider": response.provider},
        )
        return ChatResult(
            request_id=request_id,
            mode=self._mode,
            provider=response.provider,
            reply=response.text,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            finish_reason=response.finish_reason,
        )
