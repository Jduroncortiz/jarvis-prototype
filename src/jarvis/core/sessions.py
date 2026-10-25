"""Coordinate persistent turns, context, inference and explicit terminal states."""
import hashlib
import json
import threading
import time
import os
from uuid import uuid4
import unicodedata
from jarvis.i18n import response_scope, RESPONSE_LANGUAGE, translate

from jarvis.conversations import Conversations
from jarvis.models.base import ModelRequest, Turn
from jarvis.models.errors import ModelBusy, ModelContextExceeded, ModelError, ModelTimeout, ModelUnavailable
from jarvis.tools.clock import ClockTool
from jarvis.tools.relevance import assess, public_evidence
from jarvis.tools.weather import weather_plan, forecast_only
from jarvis.tools.contracts import Planner, search_plan
from jarvis.core.adaptive import Resolver, Budget
from jarvis.core.task import current, task, select
from jarvis.core.user_context import user_turns
from jarvis.core.generation_context import generation_rows
from jarvis.core.turn_intent import forecast_requirement
from jarvis.core.clarifications import Progress, TaskLimit
from jarvis.core.conversation_flow import authored_route, resumable
from jarvis.core.response_generation import output_target, content_stream, aggregate_usage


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
        self.planner = Planner(self.clock)
        from jarvis.core.turn_transport import TurnTransport
        self.transport = TurnTransport(self)

    def owned(self, owner):
        if self.auth:
            self.auth.preferences(owner)  # Disabled/missing account fails closed.
            return self.repository.for_user(owner, self.auth.limits()["conversations_per_user"])
        return self.repository  # Internal pre-migration unit tests, never HTTP.

    def browsing(self, mode):
        services = self.store.services()
        deployment = os.getenv('JARVIS_SEARCH_BACKEND', 'wikipedia')
        backend = deployment if services['search_backend'] == 'deployment' else services['search_backend']
        labels = {"wikipedia": "Wikipedia en español (enciclopédica)",
                  "duckduckgo-html": "DuckDuckGo HTML (experimental)",
                  'searxng': 'SearXNG privado (DuckDuckGo + Bing)'}
        return {"mode": mode, "backend": backend, "engine": labels.get(backend, "Motor no reconocido"),
                "enabled_in_deployment": self.tools is not None,
                'services': services, 'deployment_backend': deployment, 'resolution': self.store.resolution(),
                'weather': 'Open-Meteo (previsión por API)' if self.tools and services['weather_enabled'] else 'No disponible',
                "availability": "configured" if self.tools is not None and backend in labels and
                (backend != 'searxng' or deployment == 'searxng') and services['search_enabled'] else "not_available"}

    def operation(self, identifier, owner):
        with self.lock:
            active = self.active
            if active and active.get("conversation") == identifier and active.get("owner") == owner:
                now = time.monotonic()
                return {"request_id": active["id"], 'phase':active.get('phase', 'starting'),
                        'elapsed_seconds':round(now-active.get('started', now), 4),
                        'phase_seconds':round(now-active.get('phase_started', now), 4)}
        return None

    def revoke(self, owner):
        with self.lock:
            identifier = self.active["id"] if self.active and self.active.get("owner") == owner else None
        if identifier:
            self.cancel(identifier, owner)

    @response_scope
    def chat(self, coordinator, message, owner, guard, web_requested=False):
        if self.store.resolution()['enabled']:
            return self._adaptive_chat(message, owner, guard, web_requested)
        options = self.auth.effective(owner)
        if not self.slot.acquire(blocking=False):
            raise ModelBusy("Jarvis ya tiene una operación activa.")
        identifier = str(uuid4())
        active = {"id": identifier, "owner": owner, "cancel": threading.Event(), "guard": guard}
        with self.lock:
            self.active = active
        complete = False
        started = time.monotonic()
        try:
            deadline = time.monotonic() + options.get('request_timeout', options['timeout'])
            self._check(active, deadline)
            plan = weather_plan(message) if isinstance(message, str) else None
            if plan:
                active['uses_model'] = False
                result = self.weather(plan, options, deadline, active)
                self._check(active, deadline)
                from jarvis.core.coordinator import ChatResult
                complete = True
                return ChatResult(identifier, 'local-tool', 'Open-Meteo',
                                  result.get('reply') or result.get('error'), finish_reason='error' if result.get('error') else 'stop',
                                  navigation=result, tool_seconds=result.get('tool_seconds'), total_seconds=time.monotonic()-started)
            evidence = None
            plan = search_plan(message, options['web_mode'], web_requested) if isinstance(message, str) else None
            if plan:
                from jarvis.core.coordinator import ChatResult
                if plan['tool'] == 'clarification':
                    complete = True
                    return ChatResult(identifier, 'local-tool', 'Coordinador', plan['reply'], finish_reason='stop')
                missing = self.web_missing(plan, self.browsing(options['web_mode']))
                if missing:
                    complete = True
                    return ChatResult(identifier, 'local-tool', 'Coordinador', missing, finish_reason='stop',
                                      navigation={'state': 'unsupported', 'error': missing})
                active['uses_model'], active['uses_tools'] = False, True
                evidence = assess(plan['query'], self.tools.query(plan, deadline, identifier, owner), plan.get('url'))
                self._check(active, deadline)
                if not evidence['relevant']:
                    raise ModelError(evidence.get('error') or 'Sin fuentes pertinentes; no se puede responder con evidencia web.')
            active['uses_model'] = True
            remaining = {**options, 'timeout': deadline-time.monotonic()}
            result = coordinator.handle_message(message, options=remaining, request_id=identifier, evidence=evidence)
            self._check(active, deadline)
            from dataclasses import replace
            result = replace(result, navigation=public_evidence(evidence) if evidence else None,
                             tool_seconds=evidence.get('tool_seconds') if evidence else None,
                             total_seconds=time.monotonic()-started)
            complete = True
            return result
        finally:
            if not complete:
                self.cancel(identifier, owner)
            with self.lock:
                self.active = None
            self.slot.release()

    def _adaptive_chat(self, message, owner, guard, web_requested):
        if not isinstance(message, str) or not message.strip() or len(message.encode()) > 4096:
            raise ValueError('El mensaje debe ser texto no vacío de hasta 4 KiB.')
        repository = self.owned(owner)
        identifier = repository.create('API chat privado')['id']
        final, request_id = {}, None
        for event in self.stream(identifier, message, web_requested=web_requested, owner=owner, guard=guard):
            if event['type'] == 'start':
                request_id = event['request_id']
            if event['type'] == 'done':
                final = event
        conversation = repository.get(identifier)
        reply = conversation['messages'][-1]['content']
        evidence = {**conversation['web_runs'][-1]['evidence'], 'conversation_id': identifier}
        from jarvis.core.coordinator import ChatResult
        if final.get('error'):
            raise ModelError(final['error'])
        return ChatResult(request_id, 'adaptive', self.provider.name, reply, finish_reason=final['finish_reason'],
                          prompt_tokens=(final.get('usage') or {}).get('prompt_tokens'),
                          completion_tokens=(final.get('usage') or {}).get('completion_tokens'),
                          navigation=public_evidence(evidence), tool_seconds=evidence.get('tool_seconds'),
                          total_seconds=evidence.get('total_seconds'))

    def resolver(self, message, options, deadline, active, initial, conversation, web_requested):
        limits = {**self.store.resolution(), 'output_tokens': options.get('output_limit', 1536)}
        permitted = options['web_mode'] == 'automatic' or (options['web_mode'] == 'requested' and web_requested)
        turn = sum(m['role'] == 'user' for m in conversation['messages'])
        saved = current(conversation.get('task_context'), turn)
        from jarvis.core.conversation_flow import greeting
        if (saved and saved.get('hypothesis') == 'conversation' and not saved.get('pending')
                and greeting(saved.get('need', ''))
                and (not saved.get('current_request') or greeting(saved['current_request']))):
            # Upgrade old greeting tasks too; a greeting has no unresolved work.
            saved = None
        if not saved and not conversation.get('task_context') and conversation.get('messages'):
            # Re-enter planning with bounded owned context, not an inherited tool
            # choice or an assistant claim treated as established evidence.
            users = [m for m in conversation['messages'] if m['role']=='user'][-4:]
            observed = conversation.get('web_runs', [])[-1]['evidence'].get('observed_at', conversation['created']) if conversation.get('web_runs') else conversation['created']
            if users and time.time()-observed < 1800:
                start = conversation.get('web_runs', [])[-1]['evidence'].get('route', {}).get('start_message_id') if conversation.get('web_runs') else None
                rows = [m for m in users if start is None or m['id']>=start]
                last_route = (conversation.get('web_runs') or [{}])[-1].get('evidence', {}).get('route', {})
                if rows and last_route.get('reason') != 'greeting':
                    saved = task(rows[0]['content'], 'conversation', {}, turn)
                    saved.update(start_message_id=rows[0]['id'], original_request=rows[0]['content'])
        if saved and 'original_request' not in saved:
            # Upgrade older task summaries from the owned, literal message, never a schema example.
            requests = [m['content'] for m in conversation['messages'] if m['role'] == 'user']
            index = saved.get('turn', -1)
            if type(index) is int and 0 <= index < len(requests):
                saved = {**saved, 'need': requests[index], 'original_request': requests[index]}
        weather_continuation = saved and saved['hypothesis'] == 'weather' and options['web_mode'] != 'disabled'
        required = forecast_requirement(message, saved)
        if (not limits['enabled'] and not active.get('selected_action')) or (not initial and not permitted and not weather_continuation and not required and not saved):
            return None
        import re
        from jarvis.tools.general import canonical
        urls = []
        from jarvis.core.request_frame import frame
        for url in re.findall(r'https?://[^\s]+', frame(message).authority):
            try:
                urls.append(canonical(url.rstrip('.,;!?)')))
            except ValueError:
                pass
        navigation = self.browsing(options['web_mode'])
        if active.get('selected_action', {}).get('tool') == 'read':
            urls.append(active['selected_action']['arguments']['url'])
        def phase(kind):
            if kind != 'idle':
                self._check(active, deadline)
            with self.lock:
                active['uses_model'], active['uses_tools'] = kind == 'model', kind == 'tools'
                active['phase'] = kind
                active['phase_started'] = time.monotonic()
        def permit(action):
            tool = action['tool']
            if tool in ('clarify', 'answer', 'clock'):
                return
            weather_permission = (initial and initial.get('tool') == 'weather' and options['web_mode'] != 'disabled') or weather_continuation
            if not permitted and not (tool == 'weather' and weather_permission):
                raise ModelUnavailable('Consulta externa no autorizada por las preferencias del usuario.')
            if tool == 'weather':
                if not self.tools or not navigation['services']['weather_enabled']:
                    raise ModelUnavailable('Open-Meteo no habilitado en el despliegue.')
            else:
                missing = self.web_missing({'tool':tool}, navigation)
                if missing or not navigation['services']['read_enabled']:
                    raise ModelUnavailable(missing or 'Lectura de páginas desactivada por el administrador.')
        def execute(action, end):
            if action['tool'] == 'clock':
                return self.clock.answer(action['arguments']['message']) or {'reply':'Indica una zona horaria conocida.'}
            if active.get('place_id') and action == active.get('selected_action'):
                return self.tools.execute(action, end, active['id'], active.get('owner'), place_id=active['place_id'])
            return self.tools.execute(action, end, active['id'], active.get('owner'))
        resolver = Resolver(self.provider, execute, permit, lambda: self._check(active, deadline), phase,
                            limits, active['id'], deadline)
        from jarvis.tools.catalog import CATALOG
        availability = {'clock':True, 'weather':bool(self.tools and navigation['services']['weather_enabled'] and
                        (permitted or weather_continuation or (initial and initial.get('tool') == 'weather' and options['web_mode'] != 'disabled'))),
                        'search':bool(permitted and navigation['availability'] == 'configured' and
                                      navigation['backend'] != 'wikipedia' and navigation['services']['read_enabled']),
                        'read':bool(permitted and self.tools and navigation['services']['read_enabled']),
                        'wikipedia':bool(permitted and self.tools and navigation['services']['search_enabled'] and navigation['services']['read_enabled'])}
        resolver.catalog = {k:{**v,'available':availability[k]} for k,v in CATALOG.items()}
        resolver.persist_task = lambda value: self.owned(active.get('owner')).task_context(active['conversation'], value)
        active['resolver'] = resolver
        context = {'turn': turn, 'message_id': active.get('user_message_id')}
        # An explicit, complete forecast starts its own task without inference.
        from jarvis.tools.weather import temporal_constraint
        complete = initial and initial.get('tool') == 'weather' and initial['arguments'].get('location') and forecast_only(message) and temporal_constraint(message)
        if saved and (not complete or active.get('selected_action')):
            context['task'] = saved
            context['user_turns'] = user_turns(conversation, saved)
            last = next((m for m in reversed(conversation['messages']) if m['role']=='assistant'), None)
            if last:
                context['recent_reply'] = last['content'][:600]
        if active.get('selected_action'):
            context['selected'] = True
        return resolver, resolver.run(message, context, initial, urls, initial.get('intent') if initial else None)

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

    def web_missing(self, plan, navigation):
        services = navigation['services']
        capability = services['read_enabled'] if plan['tool'] == 'read' else services['search_enabled']
        if plan['tool'] == 'search' and navigation['backend'] == 'wikipedia':
            return 'Búsqueda general no disponible: el administrador debe instalar/activar SearXNG privado; Wikipedia es solo enciclopédica.'
        if not self.tools or not capability or (plan['tool'] == 'search' and navigation['availability'] != 'configured'):
            return 'Esta herramienta web no está habilitada. El administrador debe revisar los servicios globales y el despliegue.'

    def weather(self, plan, options, deadline, active):
        if options['web_mode'] == 'disabled':
            return {'tool': 'weather', 'state': 'unsupported', 'found': [], 'read': [], 'sources': [],
                    'reply': 'Meteorología requiere consultar Open-Meteo. Activa navegación en tus preferencias o en esta conversación.'}
        if not self.tools or not self.store.services()['weather_enabled']:
            return {'tool': 'weather', 'state': 'unsupported', 'found': [], 'read': [], 'sources': [],
                    'reply': 'Open-Meteo no está instalado: el administrador debe habilitar el servicio de herramientas.'}
        active['uses_tools'] = True
        if active.get('place_id'):
            return self.tools.execute(plan, deadline, active['id'], active.get('owner'), place_id=active['place_id'])
        return self.tools.execute(plan, deadline, active['id'], active.get('owner'))

    def delete(self, identifier, owner=None):
        repository = self.owned(owner)
        repository.get(identifier)
        # Serialize admission/deletion, not inference in unrelated conversations.
        with self.lock:
            if self.active and self.active.get('conversation') == identifier and self.active.get('owner') == owner:
                raise ModelBusy("Cancela esta operación y espera su finalización antes de eliminar.")
            repository.delete(identifier)

    def reset_task(self, identifier, owner=None):
        repository = self.owned(owner)
        repository.get(identifier)
        if not self.slot.acquire(blocking=False):
            raise ModelBusy('Termina o cancela la operación antes de iniciar otra tarea.')
        try:
            repository.task_context(identifier, None)
        finally:
            self.slot.release()

    def _check(self, active, deadline):
        if active.get("guard"):
            active["guard"]()
        if active["cancel"].is_set():
            raise InterruptedError("cancelled")
        if time.monotonic() >= deadline:
            raise ModelTimeout("Plazo completo de la petición agotado.")

    def _context(self, identifier, rows, request_id, deadline, active, options, repository=None, protected=None):
        repository = repository or self.repository
        context = self.provider.capabilities.context_tokens
        reserve = getattr(getattr(self.provider, "profile", None), "reserve_tokens", 0)
        desired = output_target(rows[-1]['content'], options, self.provider.capabilities)
        turns = tuple(Turn(row["role"], row["content"]) for row in rows)
        transport_full = sum(len(t.content.encode("utf-8")) for t in turns) > 48000 or len(turns) > 64
        tokens = 0 if transport_full else self.provider.count_tokens(turns, request_id, deadline)
        minimum = min(desired, 256) if options["length_mode"] == "auto" else desired
        notice = None
        if protected is not None:
            omitted = []
            while transport_full or tokens + minimum + reserve > context:
                self._check(active, deadline)
                index = next((n for n, row in enumerate(rows) if row['role'] == 'assistant' and row['id'] not in protected), None)
                if index is None:
                    raise ModelContextExceeded('Las instrucciones de usuario y los datos necesarios no caben en el contexto elegido.')
                omitted.append(rows[index]['id'])
                rows = rows[:index] + rows[index+1:]
                turns = tuple(Turn(row['role'], row['content']) for row in rows)
                transport_full = sum(len(t.content.encode('utf-8')) for t in turns) > 48000 or len(turns) > 64
                tokens = 0 if transport_full else self.provider.count_tokens(turns, request_id, deadline)
            notice = {'strategy': 'native_task_roles', 'omitted_assistant_ids': omitted, 'lossy': bool(omitted)} if omitted else None
            return turns, min(desired, context-tokens-reserve), notice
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
                    raise ModelContextExceeded("Fuentes y último turno no caben en contexto; reducir solicitud.")
                if cut >= len(rows)-1:
                    # Explicit failure strategy: recent-only, original always retained.
                    turns = (Turn(rows[-1]["role"], rows[-1]["content"]),)
                    tokens = self.provider.count_tokens(turns, request_id, deadline)
                    notice = {"strategy": "recent_only", "omitted": [r["id"] for r in rows[:-1]], "lossy": True}
                    break
                cut += 1
        available = context - tokens - reserve
        if available < 1 or (options["length_mode"] == "manual" and available < desired):
            raise ModelContextExceeded("El último turno no cabe con el presupuesto elegido; reducir mensaje o límite manual.")
        return turns, min(desired, available), notice

    @response_scope
    def stream(self, identifier, message, continuing=False, web_requested=False, owner=None, guard=None, submission_id=None, clarification=None, input_metadata=None):
        from jarvis.core.metrics import turn_metrics
        started, first, request_id, replayed = time.monotonic(), None, None, False
        done = None
        repository = self.owned(owner)
        stream = self._stream(identifier, message, continuing, web_requested, owner, guard, submission_id, clarification, input_metadata)
        try:
            for event in stream:
                if event['type'] == 'start':
                    request_id, replayed = event['request_id'], event.get('replayed', False)
                if event['type'] == 'delta' and event.get('text') and first is None:
                    first = round(time.monotonic()-started, 4)
                if event['type'] == 'done':
                    done = event
                else:
                    yield event
        finally:
            stream.close()
            if request_id and not replayed:
                try:
                    saved = repository.get(identifier)
                except ValueError:  # Owner may delete the cancelled conversation.
                    saved = None
                if saved:
                    evidence = next((r['evidence'] for r in saved['web_runs'] if r['request_id'] == request_id), {})
                    metrics = turn_metrics(evidence, time.monotonic()-started, first, (done or {}).get('finish_reason', 'cancelled'))
                    repository.evidence(identifier, request_id, {**evidence, 'metrics': metrics})
                    if done:
                        done = {**done, 'metrics': metrics}
        if done:
            yield done

    def _stream(self, identifier, message, continuing=False, web_requested=False, owner=None, guard=None, submission_id=None, clarification=None, input_metadata=None):
        repository = self.owned(owner)
        repository.get(identifier)  # Denied before slot acquisition or any SSE headers.
        if isinstance(message, str):
            message = unicodedata.normalize('NFC', message)
        fields = [message.strip() if isinstance(message, str) else message, continuing, web_requested]
        from jarvis.core.input_origin import validate
        input_metadata=validate(input_metadata)
        if input_metadata is not None:fields.append(input_metadata)
        if clarification is not None:
            fields.append(clarification)
        fingerprint = hashlib.sha256(json.dumps(fields, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        existing = repository.submission(identifier, submission_id, fingerprint)
        if existing:
            if guard:
                guard()
            saved = repository.get(identifier)
            rows = [m for m in saved['messages'] if m['request_id'] == existing['request_id']]
            user, reply = rows
            yield {'type': 'start', 'request_id': existing['request_id'], 'conversation_id': identifier,
                   'user_message_id': user['id'], 'assistant_message_id': reply['id'], 'message': user['content'], 'replayed': True}
            for run in saved['web_runs']:
                if run['request_id'] == existing['request_id']:
                    yield {'type': 'navigation', **public_evidence(run['evidence'])}
            if guard:
                guard()
            yield {'type': 'delta', 'text': reply['content']}
            evidence = next((r['evidence'] for r in saved['web_runs'] if r['request_id'] == existing['request_id']), {})
            yield {'type': 'done', 'finish_reason': reply['finish_reason'] or reply['status'], 'replayed': True,
                   'continuable':resumable(reply),
                   'task_status': evidence.get('resolution', {}).get('task_status')}
            return
        if not self.slot.acquire(blocking=False):
            raise ModelBusy("Jarvis ya tiene una operación activa.")
        request_id = str(uuid4())
        active = {"id": request_id, "conversation": identifier, "cancel": threading.Event(), "owner": owner, "guard": guard,
                  "uses_model": False, 'phase':'starting', 'started':time.monotonic(), 'phase_started':time.monotonic()}
        assistant, text, reason, usage = None, "", "error", None
        stream = None
        navigation = None
        generation_attempts = []
        with self.lock:
            self.active = active
        try:
            conversation = repository.get(identifier)
            if continuing:
                if not conversation["messages"] or not resumable(conversation['messages'][-1]):
                    raise ValueError("Solo se puede continuar una respuesta parcial por límite o plazo agotado.")
                message = "Continúa la respuesta anterior desde donde quedó, sin repetir lo ya escrito."
            if not isinstance(message, str) or not message.strip():
                raise ValueError("El mensaje debe ser texto no vacío.")
            if len(message.encode("utf-8")) > 4096:
                raise ValueError("Mensaje supera el límite de 4 KiB; dividirlo en turnos.")
            options = self.auth.effective(owner, conversation["options"]) if self.auth else {**self.store.options(), **conversation["options"]}
            request_started = time.monotonic()
            deadline = request_deadline = request_started + options.get('request_timeout', options['timeout'])
            self._check(active, deadline)
            if continuing and hasattr(self.provider, 'ready') and not self.provider.ready():
                raise ModelUnavailable('El modelo aún se está recuperando; el parcial se conserva. Reintenta cuando esté disponible.')
            self._check(active, deadline)
            saved_task = current(conversation.get('task_context'), sum(m['role'] == 'user' for m in conversation['messages']))
            chosen = select(saved_task, message, clarification)
            if chosen and not chosen.get('ambiguous'):
                message = ', '.join(s for s in (chosen.get('name') or chosen.get('label'), chosen.get('country')) if s)
                active['place_id'] = chosen.get('place_id')
                active['selected_action'] = chosen['action']
            previous = saved_task['entities'].get('location') if saved_task and saved_task['hypothesis'] == 'weather' else None
            selection, result = (None, None) if continuing or chosen else self.planner.local(message, previous)
            local = result if selection and selection.tool == 'clock' else None
            weather = selection.document() if selection and selection.tool == 'weather' else None
            if chosen and not chosen.get('ambiguous') and active['selected_action']['tool'] == 'weather':
                weather = active['selected_action']
            unavailable = result['reply'] if result and not local else None
            active["uses_model"] = not (chosen or local or unavailable or weather)
            user_message, assistant = repository.begin_turn(identifier, message.strip(), request_id, submission_id, fingerprint)
            active['user_message_id'] = user_message
            navigation = {**self.browsing(options["web_mode"]), "state": "no_query", "found": [], "read": [], "error": None,
                          'response_language': RESPONSE_LANGUAGE.get(),
                          'observed_at':time.time(),
                          **({'input':{'kind':'voice','origin':'client_reported','original_transcription':input_metadata['transcription'],
                                       'recognition_request_id':input_metadata['recognition_request_id'], 'submitted_text':message}}
                             if input_metadata else {}),
                          'permission':{'allowed':options['web_mode']=='automatic' or options['web_mode']=='requested' and web_requested,
                                        'explicit_request':web_requested}}
            repository.evidence(identifier, request_id, navigation)
            yield {"type": "start", "request_id": request_id, "conversation_id": identifier,
                   "user_message_id": user_message, "assistant_message_id": assistant, "message": message.strip()}
            yield {"type": "navigation", **navigation}
            self._check(active, deadline)
            if chosen and chosen.get('ambiguous'):
                progress = Progress(saved_task)
                progress.receive(saved_task['pending'], message, user_message)
                progress.value['status'] = 'no_progress'
                saved_task['progress'] = progress.document()
                repository.task_context(identifier, saved_task)
                navigation = {**navigation, 'state': 'no_progress', 'choices': saved_task['pending']['choices'],
                              'resolution': {'task_status':'no_progress', 'origin':'coordinator',
                                             'reason':'ambiguous_selection', 'counts':{'inferences':0,'queries':0,'steps':0}}}
                repository.evidence(identifier, request_id, navigation)
                text, reason = 'Tu respuesta coincide con varias opciones. He detenido este intento sin repetir la pregunta; puedes seleccionar una opción concreta o iniciar otra tarea.', 'stop'
                text = translate(text)
                repository.response(assistant, text, 'complete', reason)
                yield {'type': 'navigation', **public_evidence(navigation)}
                yield {'type': 'delta', 'text': text}
                yield {'type': 'done', 'finish_reason': reason, 'task_status':'no_progress'}
                return
            limits = self.store.resolution()
            response_budget = Budget(deadline, limits, lambda: self._check(active, deadline)) if limits['enabled'] else None
            subject = next((r['evidence'].get('search_subject') for r in reversed(conversation['web_runs'])
                            if r['evidence'].get('search_subject')), None)
            initial = active.get('selected_action') or weather or search_plan(message, options['web_mode'], web_requested, subject)
            native_reason = (authored_route(message, conversation, initial, chosen)
                             if not continuing and not local and not unavailable else None)
            if continuing and conversation['messages'] and resumable(conversation['messages'][-1]):
                native_reason = 'resume_authored_response'
            if native_reason:
                # A new writing request is not an adaptive retry. Keep the owned
                # native-role history, not a stale tool task's cumulative quota.
                last_route = (conversation['web_runs'][-1]['evidence'].get('route', {})
                              if conversation['web_runs'] else {})
                native_start = (user_message if native_reason == 'new_conversation_request' else
                    last_route.get('start_message_id') or (saved_task or {}).get('start_message_id'))
                repository.task_context(identifier, None)
                saved_task = None
                navigation['route'] = {'kind': 'conversation', 'reason': native_reason,
                                       'start_message_id': native_start}
                navigation['resolution'] = {'trace': [{'kind':'conversation_route', 'reason':native_reason}],
                    'counts': {'steps':0,'queries':0,'inferences':0}, 'origin':'coordinator'}
                repository.evidence(identifier, request_id, navigation)
            if continuing and saved_task and saved_task.get('progress'):
                progress = Progress(saved_task)
                def save_continuation():
                    saved_task['progress'] = progress.document()
                    repository.task_context(identifier, saved_task)
                progress.commit = save_continuation
                active['continuation_progress'] = progress
                response_budget = response_budget or Budget(deadline, limits, lambda: self._check(active, deadline))
                response_budget.scope = progress
                deadline = response_budget.deadline
            composition = None
            if (limits['enabled'] or chosen) and not continuing and not local and not unavailable and not native_reason:
                cycle = self.resolver(message, options, deadline, active, initial, conversation, web_requested)
                if cycle:
                    resolver, events = cycle
                    response_budget = resolver.budget
                    deadline = min(request_deadline, response_budget.deadline)
                    for state in events:
                        deadline = min(request_deadline, response_budget.deadline)
                        navigation = {**navigation, **state}
                        if initial and initial.get('query'):
                            navigation['search_subject'] = initial['query']
                        repository.evidence(identifier, request_id, navigation)
                        if resolver.task:
                            repository.task_context(identifier, resolver.task)
                        yield {'type':'navigation', **public_evidence(navigation)}
                    if resolver.reply is not None:
                        self._check(active, request_deadline if resolver.task_status == 'no_progress' else deadline)
                        text = translate(resolver.reply)
                        reason = 'error' if navigation['state'] == 'failed' else 'stop'
                        repository.response(assistant, text, 'error' if reason == 'error' else 'complete', reason, None)
                        yield {'type':'delta', 'text':text}
                        yield {'type':'done', 'finish_reason':reason, 'usage':None, 'truncated':False,
                               'task_status':navigation['resolution'].get('task_status'),
                               'provider':'adaptive', 'total_seconds':navigation['total_seconds'],
                               'resolution':navigation['resolution'], 'code':navigation['resolution']['reason']}
                        return
                    if resolver.outcome == 'answer':
                        composition = resolver.composition
                        # Terminal routing: never re-enter the legacy weather/search paths.
                        weather = None
            if weather:
                if not chosen:
                    repository.task_context(identifier, task(message, 'weather', weather['arguments'],
                                            sum(m['role'] == 'user' for m in conversation['messages'])))
                navigation = {**navigation, 'state': 'querying', 'tool': 'weather'}
                repository.evidence(identifier, request_id, navigation)
                yield {'type': 'navigation', **navigation}
                result = self.weather(weather, options, deadline, active)
                self._check(active, deadline)
                saved = task(message, 'weather', {**weather['arguments'],
                             'location': result.get('weather_location') or weather['arguments'].get('location')},
                             sum(m['role'] == 'user' for m in conversation['messages']),
                             {'question': result.get('reply'), 'choices': result.get('choices', [])}
                             if result.get('state') == 'clarification' else None)
                if result.get('error') and chosen:
                    saved = saved_task
                repository.task_context(identifier, saved)
                if saved.get('pending'):
                    result['choices'] = saved['pending']['choices']
                navigation = {**navigation, **result, 'tool': 'weather', 'weather_arguments': weather['arguments'],
                              'state': result.get('state', 'failed' if result.get('error') else 'api_data')}
                repository.evidence(identifier, request_id, navigation)
                yield {'type': 'navigation', **navigation}
                text = result.get('reply') or result.get('error') or 'Previsión no disponible; no se han obtenido datos.'
                text = translate(text)
                reason = 'error' if result.get('error') else 'stop'
                repository.response(assistant, text, 'complete' if reason == 'stop' else 'error', reason, None)
                navigation['total_seconds'] = round(time.monotonic()-request_started, 4)
                repository.evidence(identifier, request_id, navigation)
                yield {'type': 'delta', 'text': text}
                yield {'type': 'done', 'finish_reason': reason, 'usage': None, 'truncated': False,
                       'provider': 'local-tool', 'tool_seconds': result.get('tool_seconds'),
                       'total_seconds': round(time.monotonic()-request_started, 4),
                       'code': 'capability_unavailable' if result.get('state') == 'unsupported' else reason}
                return
            if local or unavailable:
                repository.task_context(identifier, None)
                navigation = {**navigation, "local_tool": local or {"tool": "capability-router", "state": "unsupported"}}
                if limits['enabled']:
                    navigation['resolution'] = {'trace':[{'kind':'finish','reason':'structured_data' if local else 'capability_unavailable'}],
                                                'counts':{'steps':1 if local else 0,'queries':0,'inferences':0},
                                                'inference_usage':[], 'reason':'structured_data' if local else 'capability_unavailable'}
                repository.evidence(identifier, request_id, navigation)
                yield {"type": "navigation", **navigation}
                text = translate(local["reply"] if local else unavailable)
                self._check(active, deadline)
                repository.response(assistant, text, "complete", "stop", None)
                reason = "stop"
                yield {"type": "delta", "text": text}
                yield {"type": "done", "finish_reason": "stop", "usage": None, "truncated": False,
                       "provider": "local-tool"}
                return
            rows = [row for row in repository.get(identifier)["messages"] if row["content"]]
            if native_reason and type(native_start) is int:
                rows = [row for row in rows if row['id'] >= native_start]
            subject = next((r['evidence'].get('search_subject') for r in reversed(conversation['web_runs'])
                            if r['evidence'].get('search_subject')), None)
            plan = None if continuing or composition else search_plan(message, options["web_mode"], web_requested, subject)
            if plan and plan['tool'] == 'clarification':
                text = translate(plan['reply'])
                repository.response(assistant, text, 'complete', 'stop', None)
                reason = 'stop'
                yield {'type': 'delta', 'text': text}
                yield {'type': 'done', 'finish_reason': 'stop', 'usage': None, 'provider': 'local-tool'}
                return
            if plan:
                missing = self.web_missing(plan, navigation)
                if missing:
                    text = translate(missing)
                    navigation = {**navigation, 'state': 'unsupported', 'error': text, 'tool': plan['tool']}
                    repository.evidence(identifier, request_id, navigation)
                    yield {'type': 'navigation', **navigation}
                    repository.response(assistant, text, 'complete', 'stop', None)
                    reason = 'stop'
                    yield {'type': 'delta', 'text': text}
                    yield {'type': 'done', 'finish_reason': 'stop', 'usage': None, 'provider': 'local-tool', 'code': 'capability_unavailable'}
                    return
                navigation = {**navigation, "state": "querying", 'tool': plan['tool'], 'search_subject': plan['query']}
                repository.evidence(identifier, request_id, navigation)
                yield {"type": "navigation", **navigation}
                self._check(active, deadline)
                if self.tools:
                    active['uses_tools'] = True
                    active['uses_model'] = False
                    evidence = self.tools.query(plan, deadline, request_id, owner)
                else:
                    evidence = {"found": [], "read": [], "error": "Componente de navegación no habilitado en este despliegue."}
                # A result link/snippet is not evidence of a completed page read.
                evidence = assess(plan['query'], evidence, plan.get("url"))
                if not evidence["read"] and not evidence.get("error"):
                    evidence["error"] = "Sin contenido leído; los resultados no verifican la respuesta."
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
                    "sufficient": False, "instruction": "Extractos pertinentes por filtro heurístico, no hechos verificados; reconocer lagunas."}, ensure_ascii=False)
                # Put external data before the latest user turn; never in system.
                rows = rows[:-1] + [{"id": "web:" + request_id, "role": "user", "content": content}] + rows[-1:]
            protected = None
            if composition:
                rows, protected, selection = generation_rows(repository.get(identifier), composition, request_id)
                resolver.record('generation_context', **selection)
                navigation['resolution']['trace'] = list(resolver.trace)
            active["uses_model"] = True
            if not active.get('resolver') and not active.get('continuation_progress'):
                repository.task_context(identifier, None)
            if response_budget:
                response_budget.take('inferences')
            if not response_budget and hasattr(self.provider, "ready") and not self.provider.ready():
                raise ModelUnavailable("Runtime no disponible.")
            turns, limit, notice = self._context(identifier, rows, request_id, deadline, active, options, repository, protected)
            if notice:
                yield {"type": "context", **notice}
            self._check(active, deadline)
            sampling = {key: options[key] for key in self.provider.capabilities.sampling}
            request = ModelRequest(request_id, message.strip(), turns, limit, sampling, deadline-time.monotonic())
            if response_budget:
                entry = {'kind': 'generation_budget', 'timeout_seconds': round(request.timeout, 4),
                         'request_remaining_seconds': round(request_deadline-time.monotonic(), 4)}
                if active.get('resolver'):
                    active['resolver'].record('generation_budget', **{k:v for k,v in entry.items() if k != 'kind'})
                navigation.setdefault('resolution', {}).setdefault('trace', []).append(entry)
                repository.evidence(identifier, request_id, navigation)
            if response_budget:
                from jarvis.presentation import WEATHER_LABEL, MODEL_LABEL
                navigation['presentation'] = {'label': WEATHER_LABEL if composition and composition.get('forecast_evidence') else MODEL_LABEL}
                repository.evidence(identifier, request_id, navigation)
                yield {'type': 'navigation', **public_evidence(navigation)}
            def take_continuation():
                if response_budget:
                    if response_budget.counts['inferences'] >= response_budget.limits['inferences']:
                        return False
                    try:
                        response_budget.take('inferences')
                    except TaskLimit:
                        return False
                return True
            stream = content_stream(self.provider, request, automatic=options['length_mode'] == 'auto',
                deadline=deadline, check=lambda: self._check(active, deadline),
                reserve=getattr(getattr(self.provider, 'profile', None), 'reserve_tokens', 0),
                attempts=generation_attempts, take_continuation=take_continuation)
            for item in stream:
                navigation['generation'] = {'attempts': generation_attempts, 'usage': aggregate_usage(generation_attempts)}
                if item['type'] == 'delta':
                    text = unicodedata.normalize('NFC', text + item['text'])
                    repository.response(assistant, text, "pending")
                    yield item
                elif item['type'] == 'generation':
                    with self.lock:
                        active['phase'] = item['phase']
                        active['phase_started'] = time.monotonic()
                    repository.evidence(identifier, request_id, navigation)
                    yield item
                elif item['type'] == 'generation_done':
                    reason, usage = item['finish_reason'], item['usage']
                    navigation['generation']['continuation_stop'] = item['continuation_stop']
            if reason not in ("stop", "length"):
                raise ModelError("El proveedor no envió una finalización válida.")
            repository.response(assistant, text, "complete", reason, usage)
            navigation['total_seconds'] = round(time.monotonic()-request_started, 4)
            if response_budget:
                navigation['resolution'] = {'trace': navigation.get('resolution', {}).get('trace', []) + [{'kind':'finish','reason':'conversation'}],
                                            'counts':dict(response_budget.counts), 'inference_usage':response_budget.usage,
                                            'response_usage':usage, 'reason':'conversation',
                                            'task_status':'resolved' if reason == 'stop' else 'incomplete', 'origin':'provider_output'}
            repository.evidence(identifier, request_id, navigation)
            yield {"type": "done", "finish_reason": reason, "usage": usage, "truncated": reason == "length",
                   'task_status':'resolved' if reason == 'stop' else 'incomplete',
                   'continuable':reason == 'length' and bool(text.strip()),
                   'tool_seconds': navigation.get('tool_seconds'),
                   'total_seconds': round(time.monotonic()-request_started, 4)}
        except (ModelError, ValueError, InterruptedError) as error:
            if assistant is None:
                raise
            if generation_attempts:
                usage = aggregate_usage(generation_attempts)
                navigation['generation'] = {'attempts': generation_attempts, 'usage': usage}
                repository.evidence(identifier, request_id, navigation)
            reason = "cancelled" if active["cancel"].is_set() else "timeout" if isinstance(error, ModelTimeout) else "error"
            if isinstance(error, TaskLimit):
                active['uses_model'] = False
                reason = 'stop'
                text = translate('He detenido este intento: se agotó el presupuesto de la tarea. Puedes iniciar una nueva tarea.')
                resolver = active.get('resolver')
                if resolver:
                    resolver.no_progress('task_budget')
                    navigation = {**navigation, **resolver.snapshot('no_progress', 'task_budget')}
                else:
                    navigation = {**(navigation or {}), 'state': 'no_progress',
                                  'resolution': {'task_status': 'no_progress', 'origin': 'coordinator', 'reason': 'task_budget'}}
                if active.get('continuation_progress'):
                    active['continuation_progress'].value['status'] = 'no_progress'
                repository.evidence(identifier, request_id, navigation)
                yield {'type': 'navigation', **public_evidence(navigation)}
                yield {'type': 'delta', 'text': text}
            if navigation and navigation["state"] == "querying":
                navigation = {**navigation, "state": "failed", "error": "Consulta interrumpida; sin evidencia de lectura."}
                repository.evidence(identifier, request_id, navigation)
                yield {"type": "navigation", **navigation}
            if assistant is not None:
                repository.response(assistant, text, 'complete' if isinstance(error, TaskLimit) else reason, reason, usage)
            partial = reason == 'timeout' and resumable({'role':'assistant','finish_reason':reason,'content':text})
            if partial:
                navigation = {**(navigation or {}), 'state':'partial_response',
                    'resolution': {**(navigation or {}).get('resolution', {}), 'task_status':'incomplete',
                                   'origin':'provider_output', 'reason':'timeout'}}
                repository.evidence(identifier, request_id, navigation)
                yield {'type':'navigation', **public_evidence(navigation)}
            yield {"type": "done", "finish_reason": reason, "error": None if isinstance(error, TaskLimit) else str(error), "code": getattr(error, "code", reason),
                   'continuable':bool(partial),
                   'task_status':'no_progress' if isinstance(error, TaskLimit) else 'incomplete' if partial else 'cancelled' if reason == 'cancelled' else 'error'}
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
            resolver = active.get('resolver')
            if resolver:
                if resolver.progress:
                    resolver.progress.complete()
                resolver.task_status = (resolver.task_status if resolver.task_status == 'no_progress' else 'cancelled' if reason == 'cancelled' else 'incomplete' if reason == 'timeout' and resumable({'role':'assistant','finish_reason':reason,'content':text}) else 'error' if reason not in ('stop', 'length')
                    else resolver.task_status or ('resolved' if reason == 'stop' else 'incomplete'))
                if resolver.progress:
                    resolver.progress.value['status'] = resolver.task_status
                resolver.persist()
            if active.get('continuation_progress'):
                progress = active['continuation_progress']
                progress.complete()
                progress.value['status'] = (progress.value.get('status') if progress.value.get('status') == 'no_progress' else
                    'cancelled' if reason == 'cancelled' else 'error' if reason not in ('stop', 'length') else 'resolved' if reason == 'stop' else 'incomplete')
                progress.commit()
            if resolver and navigation and reason not in ('stop', 'length'):
                validation_reason = navigation.get('resolution', {}).get('reason')
                resolver.record('finish', reason=reason)
                navigation = {**navigation, **resolver.snapshot('partial_response' if resolver.task_status == 'incomplete' else 'failed', validation_reason if reason == 'error' and validation_reason else reason)}
                if resolver.task_status == 'incomplete':
                    navigation['resolution']['origin'] = 'provider_output'
                repository.evidence(identifier, request_id, navigation)
            if navigation and navigation["state"] == "querying":
                navigation = {**navigation, "state": "failed", "error": "Consulta interrumpida; sin evidencia de lectura."}
                repository.evidence(identifier, request_id, navigation)
            with self.lock:
                self.active = None
            self.slot.release()
