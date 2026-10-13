"""Coordinate persistent turns, context, inference and explicit terminal states."""
import hashlib
import json
import threading
import time
from uuid import uuid4

from jarvis.conversations import Conversations
from jarvis.models.base import ModelRequest, Turn
from jarvis.models.errors import ModelBusy, ModelContextExceeded, ModelError, ModelTimeout, ModelUnavailable
from jarvis.tools.client import plan_query


class Sessions:
    def __init__(self, store, provider, tools=None, auth=None):
        self.store, self.provider = store, provider
        self.repository = Conversations(store)
        self.slot = threading.Lock()
        self.lock = threading.Lock()
        self.active = None
        self.tools = tools
        self.auth = auth

    def owned(self, owner):
        if self.auth:
            self.auth.preferences(owner)  # Disabled/missing account fails closed.
            return self.repository.for_user(owner, self.auth.limits()["conversations_per_user"])
        return self.repository  # Internal pre-migration unit tests, never HTTP.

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
            self.provider.cancel(identifier)
        except ModelError:
            pass  # Supervisor watchdog remains independent.
        return True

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
        active = {"id": request_id, "conversation": identifier, "cancel": threading.Event(), "owner": owner, "guard": guard}
        assistant, text, reason, usage = None, "", "error", None
        stream = None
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
            repository.append(identifier, "user", message.strip(), request_id=request_id)
            yield {"type": "start", "request_id": request_id, "conversation_id": identifier}
            self._check(active, deadline)
            if hasattr(self.provider, "ready") and not self.provider.ready():
                raise ModelUnavailable("Runtime no disponible.")
            rows = [row for row in repository.get(identifier)["messages"] if row["content"]]
            plan = None if continuing else plan_query(message, options["web_mode"], web_requested)
            if plan:
                if self.tools:
                    evidence = self.tools.query(plan, deadline)
                else:
                    evidence = {"found": [], "read": [], "error": "Componente de navegacion no habilitado en este despliegue."}
                repository.evidence(identifier, request_id, evidence)
                yield {"type": "sources", "found": evidence["found"],
                       "sources": [{k: v for k, v in source.items() if k != "text"} for source in evidence["read"]],
                       "error": evidence.get("error")}
                self._check(active, deadline)
                if not evidence["read"]:
                    # Deterministic failure, no inference that could invent citations.
                    raise ModelError(evidence.get("error") or "Busqueda sin fuentes leidas.")
                content = json.dumps({"type": "untrusted_web_data", "sources": [
                    {**source, "text": source["text"][:1200]} for source in evidence["read"]]}, ensure_ascii=False)
                # Put external data before the latest user turn; never in system.
                rows = rows[:-1] + [{"id": "web:" + request_id, "role": "user", "content": content}] + rows[-1:]
            turns, limit, notice = self._context(identifier, rows, request_id, deadline, active, options, repository)
            if notice:
                yield {"type": "context", **notice}
            self._check(active, deadline)
            assistant = repository.append(identifier, "assistant", "", "pending", request_id)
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
            if assistant is not None:
                repository.response(assistant, text, reason, reason, usage)
            yield {"type": "done", "finish_reason": reason, "error": str(error), "code": getattr(error, "code", reason)}
        finally:
            if stream is not None:
                stream.close()
            if reason not in ("stop", "length"):
                self.cancel(request_id, owner)
                if assistant is not None:
                    repository.response(assistant, text, reason, reason, usage)
            with self.lock:
                self.active = None
            self.slot.release()
