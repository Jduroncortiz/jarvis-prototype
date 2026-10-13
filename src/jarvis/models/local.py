from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
import json
import socket
import threading
import time

from jarvis.models.base import ModelRequest, ModelResponse, ProviderCapabilities
from jarvis.models.profiles import DEFAULT_PROFILE, load_profile
from jarvis.models.errors import (
    ModelError, ModelUnavailable, ModelTimeout, ModelBusy, ModelContextExceeded,
)

SYSTEM_MESSAGE = (
    "Responde en espanol de forma clara y breve. Cada solicitud es independiente. "
    "No tienes acceso a datos personales ni puedes guardar datos o ejecutar acciones. "
    "Reconoce cuando falta informacion."
)


class LocalProvider:
    def __init__(self, timeout: float = 120, host: str = "llama-runtime", port: int = 8081,
                 profile_id: str = DEFAULT_PROFILE):
        if timeout <= 0 or timeout > 120:
            raise ValueError("El timeout local debe estar entre 0 y 120 segundos.")
        # Only an operator/test can select a loopback endpoint; no arbitrary URLs.
        if host not in ("llama-runtime", "127.0.0.1"):
            raise ValueError("El proveedor exige un endpoint local autorizado.")
        self.timeout = timeout
        self.profile = load_profile(profile_id)
        self.host, self.port = host, port
        self._slot = threading.Lock()
        self.availability = "unknown"
        self.control_key = None
        self.dynamic_profiles = False

    @property
    def name(self) -> str:
        return f"IA local CPU: {self.profile.display_name}"

    @property
    def capabilities(self):
        return ProviderCapabilities(self.profile.context_tokens, self.profile.context_tokens - 512, True)

    @contextmanager
    def _connection(self, deadline: float):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ModelTimeout("Se agoto el plazo del modelo local.")
        connection = HTTPConnection(self.host, self.port, timeout=min(2, remaining))
        expired = threading.Event()
        active_socket = [None]

        def abort():
            expired.set()
            if active_socket[0] is not None:
                try:
                    active_socket[0].shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            connection.close()

        timer = threading.Timer(remaining, abort)
        timer.daemon = True
        timer.start()
        try:
            connection.connect()
            active_socket[0] = connection.sock
            if expired.is_set():
                raise ModelTimeout("Se agoto el plazo del modelo local.")
            connection.sock.settimeout(remaining)
            yield connection
            if expired.is_set() or time.monotonic() >= deadline:
                raise ModelTimeout("Se agoto el plazo del modelo local.")
        except (OSError, HTTPException) as error:
            if expired.is_set() or time.monotonic() >= deadline or isinstance(error, TimeoutError):
                raise ModelTimeout("Se agoto el plazo del modelo local.") from error
            raise ModelUnavailable("Modelo local no disponible.") from error
        except ModelError:
            if expired.is_set() or time.monotonic() >= deadline:
                raise ModelTimeout("Se agoto el plazo del modelo local.")
            raise
        finally:
            timer.cancel()
            connection.close()

    def _json(self, method: str, path: str, payload, deadline: float, request_id=""):
        with self._connection(deadline) as connection:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
            connection.request(method, path, body, {
                "Content-Type": "application/json", "X-Request-ID": request_id,
                **({"X-Jarvis-Key": self.control_key} if self.control_key else {}),
            })
            response = connection.getresponse()
            if response.status == 503:
                raise ModelUnavailable("Modelo local no disponible o cargando.")
            if response.status == 429:
                raise ModelBusy("El modelo local esta ocupado.")
            if response.status == 504:
                raise ModelTimeout("Se agoto el plazo del modelo local.")
            if response.status not in (200, 202):
                raise ModelError("Respuesta inesperada del runtime local.")
            raw = response.read(256 * 1024 + 1)
            if len(raw) > 256 * 1024:
                raise ModelError("Respuesta del runtime demasiado grande.")
            try:
                result = json.loads(raw)
            except (ValueError, UnicodeError, RecursionError) as error:
                raise ModelError("Respuesta JSON del runtime invalida.") from error
            if not isinstance(result, dict):
                raise ModelError("Respuesta del runtime invalida.")
            return result

    def ready(self) -> bool:
        try:
            health = self._json("GET", "/health", None, time.monotonic() + 2)
            self._sync_profile(health)
            ready = self._matches_runtime(health)
        except ModelError:
            ready = False
        self.availability = "ready" if ready else "unavailable"
        return ready

    def _sync_profile(self, health):
        if self.dynamic_profiles and health.get("status") == "ok":
            configured = health.get("profile", {})
            candidate = load_profile(configured.get("id"))
            if candidate.summary() != configured:
                raise ModelUnavailable("Identidad del perfil activo invalida.")
            self.profile = candidate

    def control_status(self):
        return self._json("GET", "/control", None, time.monotonic() + 2)

    def activate(self, profile):
        return self._json("POST", "/activate", {"profile": profile}, time.monotonic() + 2)

    def _matches_runtime(self, health):
        configured = health.get("profile")
        return health.get("status") == "ok" and isinstance(configured, dict) and configured == self.profile.summary()

    def generate(self, request: ModelRequest) -> ModelResponse:
        if not self._slot.acquire(blocking=False):
            raise ModelBusy("El modelo local esta ocupado.")
        try:
            deadline = time.monotonic() + self.timeout
            health = self._json("GET", "/health", None, deadline)
            self._sync_profile(health)
            if not self._matches_runtime(health):
                raise ModelUnavailable("El runtime no coincide con el perfil seleccionado.")
            payload = self.profile.payload(request.message, SYSTEM_MESSAGE)
            count = self._json("POST", "/v1/chat/completions/input_tokens", payload, deadline, request.request_id)
            tokens = count.get("input_tokens")
            if type(tokens) is not int or tokens < 0:
                raise ModelError("Conteo de tokens invalido.")
            if tokens + self.profile.output_tokens + self.profile.reserve_tokens > self.profile.context_tokens:
                raise ModelContextExceeded("El mensaje supera el contexto disponible.")
            result = self._json("POST", "/v1/chat/completions", payload, deadline, request.request_id)
            try:
                choice = result["choices"][0]
                text = choice["message"]["content"]
                reason = choice["finish_reason"]
                usage = result["usage"]
                prompt_tokens, completion_tokens = usage["prompt_tokens"], usage["completion_tokens"]
                self.profile.validate_reply(text, choice["message"].get("reasoning_content"))
                if reason not in ("stop", "length"):
                    raise ValueError()
                if any(type(n) is not int or n < 0 for n in (prompt_tokens, completion_tokens)):
                    raise ValueError()
                if completion_tokens > self.profile.output_tokens or result.get("model") != self.profile.alias:
                    raise ValueError()
            except (KeyError, IndexError, TypeError, ValueError) as error:
                raise ModelError("Respuesta del modelo local malformada.") from error
            self.availability = "ready"
            return ModelResponse(self.name, text, prompt_tokens, completion_tokens, reason)
        except ModelTimeout:
            self.availability = "unavailable"
            # The sidecar may only restart its own child for this active request.
            try:
                self._json("POST", "/cancel", {"request_id": request.request_id}, time.monotonic() + 2)
            except ModelError:
                pass  # The sidecar also has an independent hard watchdog.
            raise
        except ModelUnavailable:
            self.availability = "unavailable"
            raise
        finally:
            self._slot.release()
