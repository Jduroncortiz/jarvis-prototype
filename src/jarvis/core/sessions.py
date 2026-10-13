"""Coordinate persistent turns, context, inference and explicit terminal states."""
import hashlib
import json
import threading
import time
import os
from uuid import uuid4

from jarvis.conversations import Conversations
from jarvis.models.base import ModelRequest, Turn
from jarvis.models.errors import ModelBusy, ModelContextExceeded, ModelError, ModelTimeout, ModelUnavailable
from jarvis.tools.client import plan_query
from jarvis.tools.clock import ClockTool, unsupported_live_request
from jarvis.tools.relevance import assess, public_evidence
from jarvis.tools.weather import weather_plan


class Sessions:
    def __init__(self, store, provider, tools=None, auth=None):
        self.store, self.provider = store, provider
        self.repository = Conversations(store)
        self.slot = threading.Lock()
        self.lock = threading.Lock()
        self.active = None
        self.tools = tools
        self.auth = auth
        self.clock = ClockTool()

    def owned(self, owner):
        if self.auth:
            self.auth.preferences(owner)  # Disabled/missing account fails closed.
            return self.repository.for_user(owner, self.auth.limits()["conversations_per_user"])
        return self.repository  # Internal pre-migration unit tests, never HTTP.

    def browsing(self, mode):
        backend = os.getenv("JARVIS_SEARCH_BACKEND", "wikipedia")
        labels = {"wikipedia": "Wikipedia en espanol (enciclopedica)",
                  "duckduckgo-html": "DuckDuckGo HTML (experimental)"}
        return {"mode": mode, "backend": backend, "engine": labels.get(backend, "Motor no reconocido"),
                "enabled_in_deployment": self.tools is not None,
                "availability": "configured" if self.tools is not None and backend in labels else "not_available"}

    def operation(self, identifier, owner):
        with self.lock:
            active = self.active
            if active and active.get("conversation") == identifier and active.get("owner") == owner:
                return {"request_id": active["id"]}
        return None

    def revoke(self, owner):
        with self.lock:
            identifier = self.active["id"] if self.active and self.active.get("owner") == owner else None
        if identifier:
            self.cancel(identifier, owner)

    def chat(self, coordinator, message, owner, guard):
        options = self.auth.effective(owner)
        if not self.slot.acquire(blocking=False):
            raise ModelBusy("Jarvis ya tiene una operacion activa.")
        identifier = str(uuid4())
        active = {"id": identifier, "owner": owner, "cancel": threading.Event(), "guard": guard}
        with self.lock:
            self.active = active
        complete = False
        try:
            deadline = time.monotonic() + options["timeout"]
            self._check(active, deadline)
            plan = weather_plan(message) if isinstance(message, str) else None
            if plan:
                active['uses_model'] = False
                result = self.weather(plan, options, deadline, active)
                self._check(active, deadline)
                from jarvis.core.coordinator import ChatResult
                complete = True
                return ChatResult(identifier, 'local-tool', 'Open-Meteo',
                                  result.get('reply') or result.get('error'), finish_reason='stop')
            result = coordinator.handle_message(message, options=options, request_id=identifier)
            self._check(active, deadline)
            complete = True
            return result
        finally:
            if not complete:
                self.cancel(identifier, owner)
            with self.lock:
                self.active = None
            self.slot.release()

    def cancel(self, identifier, owner=None):
        with self.lock:
            active = self.active
            if not active or active["id"] != identifier or (self.auth and active.get("owner") != owner):
                return False
            if active["cancel"].is_set():
                return True
            active["cancel"].set()
        try:
            if self.tools and active.get('uses_tools'):
                self.tools.cancel(identifier, active.get('owner'))
            if active.get("uses_model", True):
                self.provider.cancel(identifier)
        except ModelError:
            pass  # Supervisor watchdog remains independent.
        return True

    def weather(self, plan, options, deadline, active):
        if options['web_mode'] == 'disabled':
            return {'tool': 'weather', 'state': 'unsupported', 'found': [], 'read': [], 'sources': [],
                    'reply': 'Meteorologia requiere consultar Open-Meteo. Activa navegacion en tus preferencias o en esta conversacion.'}
        if not self.tools:
            return {'tool': 'weather', 'state': 'unsupported', 'found': [], 'read': [], 'sources': [],
                    'reply': 'Open-Meteo no esta instalado: el administrador debe habilitar el servicio de herramientas.'}
        active['uses_tools'] = True
        return self.tools.execute(plan, deadline, active['id'], active.get('owner'))

    def delete(self, identifier, owner=None):
        repository = self.owned(owner)
        repository.get(identifier)
        if not self.slot.acquire(blocking=False):
            raise ModelBusy("Terminar o cancelar la operacion antes de eliminar.")
        try:
            repository.delete(identifier)
        finally:
            self.slot.release()

    def _check(self, active, deadline):
        if active.get("guard"):
            active["guard"]()
        if active["cancel"].is_set():
            raise InterruptedError("cancelled")
        if time.monotonic() >= deadline:
            raise ModelTimeout("Plazo completo de la peticion agotado.")

    def _context(self, identifier, rows, request_id, deadline, active, options, repository=None):
        repository = repository or self.repository
        context = self.provider.capabilities.context_tokens
        reserve = getattr(getattr(self.provider, "profile", None), "reserve_tokens", 0)
        desired = min(options["manual_tokens"] if options["length_mode"] == "manual" else 768, options.get("output_limit", 1536),
                      self.provider.capabilities.max_output_tokens)
        turns = tuple(Turn(row["role"], row["content"]) for row in rows)
        transport_full = sum(len(t.content.encode("utf-8")) for t in turns) > 48000 or len(turns) > 64
        tokens = 0 if transport_full else self.provider.count_tokens(turns, request_id, deadline)
        minimum = min(desired, 256) if options["length_mode"] == "auto" else desired
        notice = None
        if (transport_full or tokens + minimum + reserve > context) and len(rows) > 1:
            # Bounded extractive summaries: quotes only, never invented facts/system turns.
            cut = max(1, len(rows) - 6)
            protected_web = next((n for n, row in enumerate(rows) if str(row["id"]).startswith("web:")), None)
            if protected_web is not None:
                cut = min(cut, protected_web)
            while True:
                self._check(active, deadline)
                older, recent = rows[:cut], rows[cut:]
                excerpts = [{"id": row["id"], "role": row["role"], "quote": row["content"][:180]}
                            for row in older[-6:]]
                text = json.dumps({"type": "partial_history_quotes", "excerpts": excerpts}, ensure_ascii=False)
                digest = hashlib.sha256(json.dumps([(r["id"], r["content"]) for r in older]).encode()).hexdigest()
                turns = (Turn("user", text),) + tuple(Turn(row["role"], row["content"]) for row in recent)
                oversized = sum(len(t.content.encode("utf-8")) for t in turns) > 48000
                tokens = context if oversized else self.provider.count_tokens(turns, request_id, deadline)
                if tokens + minimum + reserve <= context:
                    summary_id = repository.summary(identifier, [row["id"] for row in older], text, digest)
                    notice = {"strategy": "extractive_partial", "summary_id": summary_id,
                              "covered": [row["id"] for row in older], "lossy": True}
                    break
                if protected_web is not None and cut >= protected_web:
                    raise ModelContextExceeded("Fuentes y ultimo turno no caben en contexto; reducir solicitud.")
                if cut >= len(rows)-1:
                    # Explicit failure strategy: recent-only, original always retained.
                    turns = (Turn(rows[-1]["role"], rows[-1]["content"]),)
                    tokens = self.provider.count_tokens(turns, request_id, deadline)
                    notice = {"strategy": "recent_only", "omitted": [r["id"] for r in rows[:-1]], "lossy": True}
                    break
                cut += 1
        available = context - tokens - reserve
        if available < 1 or (options["length_mode"] == "manual" and available < desired):
            raise ModelContextExceeded("El ultimo turno no cabe con el presupuesto elegido; reducir mensaje o limite manual.")
        return turns, min(desired, available), notice

    def stream(self, identifier, message, continuing=False, web_requested=False, owner=None, guard=None):
        repository = self.owned(owner)
        repository.get(identifier)  # Denied before slot acquisition or any SSE headers.
        if not self.slot.acquire(blocking=False):
            raise ModelBusy("Jarvis ya tiene una operacion activa.")
        request_id = str(uuid4())
        active = {"id": request_id, "conversation": identifier, "cancel": threading.Event(), "owner": owner, "guard": guard,
                  "uses_model": False}
        assistant, text, reason, usage = None, "", "error", None
        stream = None
        navigation = None
        with self.lock:
            self.active = active
        try:
            conversation = repository.get(identifier)
            if continuing:
                if not conversation["messages"] or conversation["messages"][-1]["finish_reason"] != "length":
                    raise ValueError("Solo se puede continuar una respuesta truncada.")
                message = "Continua la respuesta anterior desde donde quedo, sin repetir lo ya escrito."
            if not isinstance(message, str) or not message.strip():
                raise ValueError("El mensaje debe ser texto no vacio.")
            if len(message.encode("utf-8")) > 4096:
                raise ValueError("Mensaje supera el limite de 4 KiB; dividirlo en turnos.")
            options = self.auth.effective(owner, conversation["options"]) if self.auth else {**self.store.options(), **conversation["options"]}
            deadline = time.monotonic() + options["timeout"]
            self._check(active, deadline)
            local = None if continuing else self.clock.answer(message)
            previous = next((r['evidence'].get('weather_location') for r in reversed(conversation['web_runs'])
                             if r['evidence'].get('weather_location')), None)
            weather = None if continuing or local else weather_plan(message, previous)
            unavailable = None if continuing or local else unsupported_live_request(message)
            active["uses_model"] = not (local or unavailable or weather)
            user_message, assistant = repository.begin_turn(identifier, message.strip(), request_id)
            navigation = {**self.browsing(options["web_mode"]), "state": "no_query", "found": [], "read": [], "error": None}
            repository.evidence(identifier, request_id, navigation)
            yield {"type": "start", "request_id": request_id, "conversation_id": identifier,
                   "user_message_id": user_message, "assistant_message_id": assistant, "message": message.strip()}
            yield {"type": "navigation", **navigation}
            self._check(active, deadline)
            if weather:
                navigation = {**navigation, 'state': 'querying', 'tool': 'weather'}
                repository.evidence(identifier, request_id, navigation)
                yield {'type': 'navigation', **navigation}
                result = self.weather(weather, options, deadline, active)
                self._check(active, deadline)
                navigation = {**navigation, **result, 'tool': 'weather',
                              'state': result.get('state', 'failed' if result.get('error') else 'api_data')}
                repository.evidence(identifier, request_id, navigation)
                yield {'type': 'navigation', **navigation}
                text = result.get('reply') or result.get('error') or 'Prevision no disponible; no se han obtenido datos.'
                reason = 'error' if result.get('error') else 'stop'
                repository.response(assistant, text, 'complete' if reason == 'stop' else 'error', reason, None)
                yield {'type': 'delta', 'text': text}
                yield {'type': 'done', 'finish_reason': reason, 'usage': None, 'truncated': False,
                       'provider': 'local-tool', 'tool_seconds': result.get('tool_seconds'),
                       'total_seconds': round(options['timeout'] - (deadline - time.monotonic()), 4),
                       'code': 'capability_unavailable' if result.get('state') == 'unsupported' else reason}
                return
            if local or unavailable:
                navigation = {**navigation, "local_tool": local or {"tool": "capability-router", "state": "unsupported"}}
                repository.evidence(identifier, request_id, navigation)
                yield {"type": "navigation", **navigation}
                text = local["reply"] if local else unavailable
                self._check(active, deadline)
                repository.response(assistant, text, "complete", "stop", None)
                reason = "stop"
                yield {"type": "delta", "text": text}
                yield {"type": "done", "finish_reason": "stop", "usage": None, "truncated": False,
                       "provider": "local-tool"}
                return
            rows = [row for row in repository.get(identifier)["messages"] if row["content"]]
            plan = None if continuing else plan_query(message, options["web_mode"], web_requested)
            if plan:
                navigation = {**navigation, "state": "querying"}
                repository.evidence(identifier, request_id, navigation)
                yield {"type": "navigation", **navigation}
                self._check(active, deadline)
                if self.tools:
                    evidence = self.tools.query(plan, deadline)
                else:
                    evidence = {"found": [], "read": [], "error": "Componente de navegacion no habilitado en este despliegue."}
                # A result link/snippet is not evidence of a completed page read.
                evidence = assess(message, evidence, plan.get("url"))
                if not evidence["read"] and not evidence.get("error"):
                    evidence["error"] = "Sin contenido leido; los resultados no verifican la respuesta."
                navigation = {**navigation, **evidence, "state": "sources_read" if evidence["relevant"] else "no_relevant_sources" if evidence["read"] else "failed"}
                repository.evidence(identifier, request_id, navigation)
                yield {"type": "navigation", **public_evidence(navigation)}
                yield {"type": "sources", "found": evidence["found"],
                       "sources": [{k: v for k, v in source.items() if k != "text"} for source in evidence["relevant"]],
                       "error": evidence.get("error")}
                self._check(active, deadline)
                if not evidence["relevant"]:
                    # Deterministic failure, no inference that could invent citations.
                    raise ModelError(evidence.get("error") or "Sin fuentes pertinentes; no hay evidencia para una respuesta basada en la web.")
                content = json.dumps({"type": "untrusted_web_data", "sources": [
                    {**source, "text": source["text"][:1200]} for source in evidence["relevant"]],
                    "sufficient": False, "instruction": "Extractos pertinentes por filtro heuristico, no hechos verificados; reconocer lagunas."}, ensure_ascii=False)
                # Put external data before the latest user turn; never in system.
                rows = rows[:-1] + [{"id": "web:" + request_id, "role": "user", "content": content}] + rows[-1:]
            active["uses_model"] = True
            if hasattr(self.provider, "ready") and not self.provider.ready():
                raise ModelUnavailable("Runtime no disponible.")
            turns, limit, notice = self._context(identifier, rows, request_id, deadline, active, options, repository)
            if notice:
                yield {"type": "context", **notice}
            self._check(active, deadline)
            sampling = {key: options[key] for key in self.provider.capabilities.sampling}
            request = ModelRequest(request_id, message.strip(), turns, limit, sampling, deadline-time.monotonic())
            stream = self.provider.stream(request)
            for delta in stream:
                self._check(active, deadline)
                if delta.text:
                    updated = text + delta.text
                    if len(updated.encode("utf-8")) > 16384:
                        raise ModelError("Respuesta supera 16 KiB; texto parcial conservado.")
                    text = updated
                    repository.response(assistant, text, "pending")
                    yield {"type": "delta", "text": delta.text}
                if delta.finish_reason:
                    reason = delta.finish_reason
                    usage = {"prompt_tokens": delta.prompt_tokens, "completion_tokens": delta.completion_tokens}
            if reason not in ("stop", "length"):
                raise ModelError("Proveedor no envio una finalizacion valida.")
            repository.response(assistant, text, "complete", reason, usage)
            yield {"type": "done", "finish_reason": reason, "usage": usage, "truncated": reason == "length"}
        except (ModelError, ValueError, InterruptedError) as error:
            reason = "cancelled" if active["cancel"].is_set() else "timeout" if isinstance(error, ModelTimeout) else "error"
            if navigation and navigation["state"] == "querying":
                navigation = {**navigation, "state": "failed", "error": "Consulta interrumpida; sin evidencia de lectura."}
                repository.evidence(identifier, request_id, navigation)
                yield {"type": "navigation", **navigation}
            if assistant is not None:
                repository.response(assistant, text, reason, reason, usage)
            yield {"type": "done", "finish_reason": reason, "error": str(error), "code": getattr(error, "code", reason)}
        except GeneratorExit:
            reason = "cancelled"
            raise
        finally:
            if stream is not None:
                stream.close()
            if reason not in ("stop", "length"):
                self.cancel(request_id, owner)
                if assistant is not None:
                    repository.response(assistant, text, reason, reason, usage)
            if navigation and navigation["state"] == "querying":
                navigation = {**navigation, "state": "failed", "error": "Consulta interrumpida; sin evidencia de lectura."}
                repository.evidence(identifier, request_id, navigation)
            with self.lock:
                self.active = None
            self.slot.release()
