from hashlib import sha256

from jarvis.models.base import ModelRequest, ModelResponse, ProviderCapabilities, ModelDelta
from jarvis.i18n import RESPONSE_LANGUAGE


class FakeDeterministicProvider:
    """Provider for infrastructure tests; it is not an AI model."""

    capabilities = ProviderCapabilities(2048, 1536, True)

    def count_tokens(self, turns, request_id, deadline):
        # Synthetic tokenization only; not a substitute for a model tokenizer.
        return 40 + sum(len(turn.content.split()) + 8 for turn in turns)

    def cancel(self, request_id):
        return True

    def stream(self, request):
        response = self.generate(request)
        words = response.text.split()
        limit = request.max_tokens or len(words)
        for word in words[:limit]:
            yield ModelDelta(text=word + " ")
        yield ModelDelta(finish_reason="length" if len(words) > limit else "stop",
                         prompt_tokens=self.count_tokens(request.turns, request.request_id, 0),
                         completion_tokens=min(len(words), limit))

    @property
    def name(self) -> str:
        return "modo de prueba: proveedor ficticio determinista"

    def generate(self, request: ModelRequest) -> ModelResponse:
        if request.purpose in ('plan', 'revise', 'evaluate', 'context'):
            import json
            decision = {'goal': 'conversation', 'tool': 'answer', 'arguments': {}}
            if request.purpose == 'evaluate':
                decision = {'verdict': 'stop', 'reason': 'missing', 'quotes': [], 'inference': '', 'next': None}
            if request.purpose == 'context':
                decision = {'relation': 'ambiguous', 'need': 'Modo de prueba, continuidad no evaluada',
                            'goal': 'conversation', 'tool': 'clarify',
                            'arguments': {'question': 'Modo de prueba: indica una solicitud completa.'}}
            return ModelResponse(self.name, json.dumps(decision), self.count_tokens(request.turns, request.request_id, 0),
                                 24, 'stop')  # Synthetic protocol response, not semantic AI.
        normalized = " ".join(request.message.split())
        digest = sha256(normalized.lower().encode("utf-8")).hexdigest()[:12]
        text = (
            "Modo de prueba: proveedor ficticio determinista. "
            "Esta respuesta confirma que la interfaz, el coordinador y el "
            "adaptador de modelos están conectados; todavía no es conversación "
            f"con IA real. Mensaje recibido: {normalized!r}. "
            f"Huella local: {digest}."
        )
        if RESPONSE_LANGUAGE.get() == 'en':
            text = ('Test mode: deterministic fake provider. This confirms the interface, coordinator and model adapter are connected; this is not a conversation with real AI. '
                    f'Received message: {normalized!r}. Local fingerprint: {digest}.')
        return ModelResponse(provider=self.name, text=text)
