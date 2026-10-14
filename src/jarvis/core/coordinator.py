from dataclasses import dataclass
import logging
import json
import time
from uuid import uuid4

from jarvis.models.base import ModelProvider, ModelRequest, Turn
from jarvis.models.errors import ModelContextExceeded, ModelUnavailable
from jarvis.tools.clock import ClockTool, unsupported_live_request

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
    navigation: dict | None = None
    tool_seconds: float | None = None
    total_seconds: float | None = None


class Coordinator:
    def __init__(self, provider: ModelProvider, mode: str) -> None:
        self._provider = provider
        self._mode = mode
        self.options_store = None
        self.clock = ClockTool()

    @property
    def provider(self):
        return self._provider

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
        profile = getattr(self._provider, "confirmed_profile", getattr(self._provider, "profile", None))
        return profile.summary() if profile else None

    def handle_message(self, message: str, options=None, request_id=None, evidence=None) -> ChatResult:
        if not isinstance(message, str):
            raise ValueError("El mensaje debe ser una cadena de texto.")
        cleaned_message = message.strip()
        if not cleaned_message:
            raise ValueError("El mensaje no puede estar vacío.")
        if len(cleaned_message.encode("utf-8")) > 4096:
            raise ValueError("Mensaje supera 4 KiB.")

        request_id = request_id or str(uuid4())
        local = self.clock.answer(cleaned_message)
        unavailable = unsupported_live_request(cleaned_message) if local is None else None
        if local or unavailable:
            return ChatResult(request_id, "local-tool", "Reloj local" if local else "Capacidad no disponible",
                              local["reply"] if local else unavailable, finish_reason="stop")
        LOGGER.info(
            "chat_request_received",
            extra={"request_id": request_id, "message_length": len(cleaned_message)},
        )

        request = ModelRequest(request_id=request_id, message=cleaned_message)
        if options is not None or self.options_store:
            options = options if options is not None else self.options_store.options()
            deadline = time.monotonic() + options["timeout"]
            if not self.ready():
                raise ModelUnavailable("Modelo no disponible.")
            turns = (Turn("user", cleaned_message),)
            if evidence:
                content = json.dumps({'type': 'untrusted_web_data', 'sufficient': False,
                                      'sources': [{**s, 'text': s['text'][:1200]} for s in evidence['relevant']]}, ensure_ascii=False)
                turns = (Turn('user', content),) + turns
            tokens = self._provider.count_tokens(turns, request_id, deadline)
            reserve = getattr(getattr(self._provider, "profile", None), "reserve_tokens", 0)
            available = self._provider.capabilities.context_tokens - tokens - reserve
            desired = options["manual_tokens"] if options["length_mode"] == "manual" else 768
            desired = min(desired, options.get("output_limit", 1536))
            limit = min(desired, available, self._provider.capabilities.max_output_tokens)
            if limit < 1 or (options["length_mode"] == "manual" and limit < desired):
                raise ModelContextExceeded("Mensaje y salida manual exceden el contexto.")
            request = ModelRequest(request_id, cleaned_message, turns, limit,
                                   {key: options[key] for key in self._provider.capabilities.sampling},
                                   deadline - time.monotonic())
        response = self._provider.generate(request)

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
