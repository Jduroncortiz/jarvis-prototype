"""Browser authentication and ownership boundary; internal secrets are not accepted."""
from dataclasses import asdict
from http.cookies import SimpleCookie, CookieError
import hmac
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from jarvis.auth import AuthError, SESSION_SECONDS
from jarvis.conversations import ConversationNotFound
from jarvis.interfaces.http import JarvisRequestHandler, RequestBodyError
from jarvis.interfaces.account_page import LOGIN_HTML, ACCOUNT_HTML, ADMIN_HTML, SESSION_JS
from jarvis.interfaces.chat_page import CHAT_HTML
from jarvis.interfaces.settings_page import SETTINGS_HTML
from jarvis.interfaces.ui import NAV, UI_CSS, UI_JS
from jarvis.models.errors import ModelError, ModelBusy
from jarvis.voice.base import VoiceError
from jarvis.interfaces.voice_ui import VOICE_JS
from jarvis.recognition.base import RecognitionError
from jarvis.recognition.whisper import MAX_UPLOAD_BYTES
from jarvis.interfaces.conversation_page import CONVERSATION_HTML, CONVERSATION_JS, CAPTURE_JS, CAPTURE_WORKLET
from jarvis.interfaces.language_ui import LANGUAGE_JS
from jarvis.i18n import translate, catalog
from jarvis.model_library.manager import LibraryError
from jarvis.interfaces.models_page import MODELS_HTML
from jarvis.interfaces.workspace import page as workspace_page


class AccountRequestHandler(JarvisRequestHandler):
    def end_headers(self):
        if getattr(self, "pending_cookie", None):
            self.send_header("Set-Cookie", self.pending_cookie)
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def _origin(self, mutation=False):
        if self.headers.get_all("Host", []) != [urlsplit(self.server.public_origin).netloc]:
            raise AuthError("Host no permitido.", 403)
        origins = self.headers.get_all("Origin", [])
        if (mutation and origins != [self.server.public_origin]) or (origins and origins != [self.server.public_origin]):
            raise AuthError("Origen no permitido.", 403)
        if mutation and self.headers.get_content_type() != "application/json":
            raise AuthError("Content-Type application/json requerido.", 403)

    def _token(self):
        values = self.headers.get_all("Cookie", [])
        if len(values) != 1 or values[0].count("jarvis_session=") != 1:
            raise AuthError()
        try:
            cookie = SimpleCookie(values[0])
            return cookie["jarvis_session"].value
        except (CookieError, KeyError):
            raise AuthError() from None

    def _session(self, mutation=False, admin=False):
        self._origin(mutation)
        if not self.server.auth.ready:
            raise AuthError("Crear el primer administrador mediante el comando local.", 503)
        self.token = self._token()
        actor = self.server.auth.session(self.token)
        self.ui_language = self.server.auth.languages(actor['id'])['ui']
        if mutation:
            supplied = self.headers.get_all("X-CSRF-Token", [])
            if len(supplied) != 1 or not supplied[0].isascii() or not hmac.compare_digest(supplied[0], actor["csrf"]):
                raise AuthError("CSRF no válido.", 403)
        if admin and actor["role"] != "admin":
            raise AuthError("Permiso de administrador requerido.", 403)
        return actor

    def _guard(self, token):
        try:
            self.server.auth.session(token, touch=False)
        except AuthError:
            raise InterruptedError("Sesión caducada o revocada.") from None

    def _cookie(self, token="", age=0):
        secure = "; Secure" if self.server.public_origin.startswith("https://") else ""
        self.pending_cookie = f"jarvis_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}"

    def _failure(self, error):
        self.close_connection = True
        if isinstance(error, AuthError):
            status = error.status
        elif isinstance(error, ConversationNotFound):
            status = 404
        elif isinstance(error, (RequestBodyError, ModelError, VoiceError, RecognitionError, LibraryError)):
            status = error.status
        else:
            status = 400
        locale = getattr(self, 'ui_language', self.headers.get('X-Jarvis-Language', 'es'))
        body = {"error": translate(str(error), locale), "code": getattr(error, "code", "request_error")}
        if isinstance(error, RecognitionError) and error.metrics:
            body['metrics'] = error.metrics
        self._send_json(body, status)

    def do_GET(self):
        from jarvis.interfaces.voice_api import handle as voice_api_handle
        if voice_api_handle(self, mutation=False):
            return
        if self.path in ('/tasks','/coding-tasks.js'):
            try:
                actor=self._session(admin=True)
                if self.path=='/tasks':
                    from jarvis.interfaces.coding_page import page
                    self._send_text(page(actor),'text/html; charset=utf-8')
                else:self._send_text(Path(__file__).with_name('coding-tasks.js').read_text(encoding='utf-8'),'text/javascript; charset=utf-8')
            except AuthError as error:self._failure(error)
            return
        from jarvis.coding.http import handle as coding_handle
        try:
            if coding_handle(self): return
        except AuthError as error:
            self._failure(error)
            return
        if self.path in ('/workspace.js','/workspace-chat.js','/workspace-settings.js'):
            self._send_text(Path(__file__).with_name(self.path[1:]).read_text(encoding='utf-8'),'text/javascript; charset=utf-8')
            return
        if self.path in ('/voice-cycle.js', '/vad-capture.js', '/continuous-voice.js', '/models.js', '/speech-queue.js'):
            name = {'/voice-cycle.js':'voice_cycle.js','/vad-capture.js':'vad_capture.js','/continuous-voice.js':'continuous_voice.js','/models.js':'models.js','/speech-queue.js':'speech_queue.js'}[self.path]
            self._send_text(Path(__file__).with_name(name).read_text(encoding='utf-8'), 'text/javascript; charset=utf-8')
            return
        if self.path.startswith('/vad/'):
            from jarvis.recognition.vad import asset
            try:
                raw, mime = asset(self.path.removeprefix('/vad/'))
            except (OSError, ValueError):
                self._send_json({'error':'VAD no disponible.', 'code':'vad_unavailable'},503)
                return
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.end_headers()
            try:
                self.connection.settimeout(5)
                self.wfile.write(raw)
            except (OSError, TimeoutError):
                self.close_connection=True
            return
        pages = {"/": CHAT_HTML, "/index.html": CHAT_HTML, "/login": LOGIN_HTML,
                 '/conversation': CONVERSATION_HTML,
                 "/settings": SETTINGS_HTML, "/account": ACCOUNT_HTML, "/admin": ADMIN_HTML, '/models':MODELS_HTML}
        views=('/settings/preferences','/settings/account','/settings/information','/settings/models','/settings/users','/settings/system')
        if self.path in pages or self.path in views:
            # Under the HTTPS configuration, redirect before rendering any password
            # fields on an HTTP page. TLS termination stays in the fixed relay.
            actor=None;locale='es'
            if self.path!='/login':
                try:actor=self._session();locale=self.ui_language
                except AuthError:
                    self.send_response(303);self.send_header('Location','/login');self.end_headers();return
                redirects={'/index.html':'/','/settings':'/settings/preferences','/account':'/settings/preferences',
                           '/models':'/settings/models' if actor['role']=='admin' else '/settings/information',
                           '/admin':'/settings/users' if actor['role']=='admin' else '/settings/information'}
                destination=redirects.get(self.path)
                if actor['role']!='admin' and self.path in views[3:]:destination='/settings/information'
                if destination:
                    self.send_response(303);self.send_header('Location',destination);self.send_header('Cache-Control','no-store');self.end_headers();return
            else:
                try:
                    cookie=SimpleCookie(self.headers.get('Cookie',''));locale='en' if cookie.get('jarvis_ui_language') and cookie['jarvis_ui_language'].value=='en' else 'es'
                except CookieError:pass
            self._send_text(workspace_page(self.path,actor,locale,self.server.public_origin), "text/html; charset=utf-8")
            return
        if self.path == '/i18n.js':
            self._send_text(LANGUAGE_JS, 'text/javascript; charset=utf-8')
            return
        if self.path == '/i18n/en.json':
            self._send_json(catalog())
            return
        if self.path == "/session.js":
            self._send_text(SESSION_JS, "text/javascript; charset=utf-8")
            return
        if self.path == '/voice.js':
            self._send_text(VOICE_JS, 'text/javascript; charset=utf-8')
            return
        if self.path in ('/conversation.js','/capture.js','/capture-worklet.js'):
            self._send_text({'/conversation.js':CONVERSATION_JS,'/capture.js':CAPTURE_JS,'/capture-worklet.js':CAPTURE_WORKLET}[self.path], 'text/javascript; charset=utf-8')
            return
        if self.path in ("/ui.css", "/ui.js"):
            self._send_text(UI_CSS if self.path == "/ui.css" else UI_JS,
                            "text/css; charset=utf-8" if self.path == "/ui.css" else "text/javascript; charset=utf-8")
            return
        if self.path in ("/health", "/ready"):
            super().do_GET()
            return
        try:
            actor = self._session(admin=self.path == "/api/admin/users")
            owner, auth = actor["id"], self.server.auth
            if self.path == "/api/session":
                self._send_json({**actor, 'languages':auth.languages(owner), "secure_transport": self.server.public_origin.startswith("https://")})
            elif self.path == '/api/languages':
                self._send_json({'languages':auth.languages(owner)})
            elif self.path == "/api/preferences":
                self._send_json({"preferences": auth.preferences(owner), "effective_options": auth.effective(owner), "limits": auth.limits()})
            elif self.path == '/api/model-library':
                if not self.server.library:raise LibraryError('library_not_configured',503)
                self._send_json({**self.server.library.state(owner),'role':actor['role']})
            elif self.path == '/api/voice/settings':
                self._send_json(self.server.voice.settings(owner))
            elif self.path == '/api/recognition/settings':
                self._send_json(self.server.recognition.settings(owner))
            elif self.path.startswith('/api/conversations/') and len(self.path.strip('/').split('/')) == 5 and self.path.strip('/').split('/')[3] == 'speech':
                parts=self.path.strip('/').split('/')
                if not parts[4].isascii() or not parts[4].isdigit():raise ValueError('Mensaje de voz inválido.')
                self._send_json(self.server.voice.segment_status(owner, parts[2], int(parts[4])))
            elif self.path == "/api/admin/users":
                self._send_json({"users": auth.users()})
            elif self.path == "/api/settings":
                provider = self.server.coordinator.provider
                status = provider.control_status() if hasattr(provider, "control_status") else {
                    "provider": provider.name, "status": "fake-test", "profiles": [], "operation": None}
                # Users can inspect the single global model, never its control secret.
                self._send_json({**status, "options": self.server.store.options(), "limits": auth.limits(),
                                 'model_library':self.server.library is not None,
                                 "capabilities": asdict(provider.capabilities), "role": actor["role"],
                                 "browsing": self.server.sessions.browsing(auth.effective(owner)['web_mode'])})
            elif self.path == "/api/conversations":
                self._send_json({"conversations": self.server.sessions.owned(owner).list()})
            elif self.path.startswith("/api/conversations/") and len(self.path.strip("/").split("/")) == 3:
                conversation = self.server.sessions.owned(owner).get(self.path.split("/")[-1])
                effective = auth.effective(owner, conversation["options"])
                self._send_json({**conversation, "effective_options": effective,
                                 "browsing": self.server.sessions.browsing(effective["web_mode"]),
                                 "operation": self.server.sessions.operation(conversation["id"], owner)})
            else:
                self._send_json({"error": "No encontrado."}, 404)
        except (AuthError, ValueError, ModelError, VoiceError, RecognitionError) as error:
            self._failure(error)

    def do_POST(self):
        from jarvis.interfaces.voice_api import handle as voice_api_handle
        if voice_api_handle(self, mutation=True):
            return
        from jarvis.coding.http import handle as coding_handle
        try:
            if coding_handle(self, mutation=True): return
        except AuthError as error:
            self._failure(error)
            return
        try:
            auth = self.server.auth
            if self.path == "/api/login":
                self._origin(mutation=True)
                if not auth.ready:
                    raise AuthError("Crear el primer administrador mediante el comando local.", 503)
                body = self._read_json()
                token, actor = auth.login(body.get("username"), body.get("password"), self.client_address[0])
                self._cookie(token, SESSION_SECONDS)
                self._send_json(actor)
                return
            admin = self.path.startswith("/api/admin/") or self.path in ("/api/settings", "/api/models/activate", "/api/limits")
            actor = self._session(mutation=True, admin=admin)
            token, owner = self.token, actor["id"]
            body = self._read_json(MAX_UPLOAD_BYTES) if self.path == '/api/recognition' else self._read_json()
            # Reading a slow body must not authorize a now-revoked session.
            actor = self._session(mutation=True, admin=admin)
            if self.path == "/api/logout":
                auth.logout(token)
                self.server.sessions.revoke(owner)
                self.server.voice.cancel(owner)
                self.server.recognition.cancel(owner)
                if self.server.library:self.server.library.revoke(owner)
                self._cookie()
                self._send_json({"logged_out": True})
            elif self.path == '/api/languages':
                self._send_json({'languages':auth.languages(owner, body)})
            elif self.path == "/api/password":
                auth.change_password(owner, body.get("old_password"), body.get("password"),
                                     guard=lambda: self._session(mutation=True))
                self._cookie()
                self._send_json({"changed": True, "login_required": True})
            elif self.path in ("/api/preferences", "/api/preferences/reset"):
                self._send_json({"preferences": auth.update_preferences(owner, body, self.path.endswith("/reset"))})
            elif self.path == '/api/voice/settings':
                self._send_json(self.server.voice.settings(owner, body))
            elif self.path == '/api/recognition':
                result = self.server.recognition.transcribe(owner,body,lambda: self._guard(token))
                self._send_json({'text':result.text,'transcription_seconds':result.seconds,
                                 'audio_seconds':result.audio_seconds,'metrics':result.metrics})
            elif self.path == '/api/recognition/cancel':
                from jarvis.recognition.service import identifier
                self._send_json({'cancelled':self.server.recognition.cancel(owner,identifier(body.get('request_id')))})
            elif self.path == '/api/voice/cancel':
                from uuid import UUID
                identifier = body.get('request_id')
                if not isinstance(identifier, str) or len(identifier) != 36 or str(UUID(identifier)) != identifier:
                    raise ValueError('Identificador de voz inválido.')
                self._send_json({'cancelled': self.server.voice.cancel(owner, identifier)})
            elif self.path == '/api/voice':
                result = self.server.voice.synthesize(owner, body, lambda: self._guard(token))
                self._guard(token)
                self.send_response(200)
                self.send_header('Content-Type', 'audio/wav')
                self.send_header('Content-Length', str(len(result.content)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Server-Timing', f'tts;dur={result.synthesis_seconds*1000:.3f}')
                metrics={k:v for k,v in result.metrics.items() if k in ('verify_seconds','engine_load_seconds','worker_seconds','first_chunk_seconds','peak_rss_kib') and (v is None or type(v) in (int,float))}
                self.send_header('X-Jarvis-TTS-Metrics',json.dumps(metrics))
                self.send_header('X-Jarvis-Audio-Duration',str(result.duration_seconds))
                if result.segment_id:
                    self.send_header('X-Jarvis-Segment-ID', result.segment_id)
                self.end_headers()
                try:
                    self.wfile.write(result.content)
                except (BrokenPipeError, ConnectionError, TimeoutError):
                    self.close_connection = True
            elif self.path == "/api/admin/users":
                auth.create_user(body.get("username"), body.get("password"), body.get("role", "user"),
                                 guard=lambda: self._session(mutation=True, admin=True))
                self._send_json({"created": True}, 201)
            elif self.path.startswith("/api/admin/users/") and len(self.path.strip("/").split("/")) == 4:
                auth.update_user(self.path.split("/")[-1], body,
                                 guard=lambda: self._session(mutation=True, admin=True))
                self._send_json({"updated": True})
            elif self.path == "/api/settings":
                with self.server.store.lock:
                    self._session(mutation=True, admin=True)
                    result = self.server.store.update_options(body)
                self._send_json({"options": result})
            elif self.path == '/api/admin/services':
                if not self.server.sessions.slot.acquire(blocking=False):
                    raise ModelBusy('Terminar o cancelar la operación antes de cambiar servicios globales.')
                try:
                    self._session(mutation=True, admin=True)
                    self._send_json({'services': self.server.store.update_services(body)})
                finally:
                    self.server.sessions.slot.release()
            elif self.path == '/api/admin/resolution':
                if not self.server.sessions.slot.acquire(blocking=False):
                    raise ModelBusy('Terminar o cancelar la operación antes de cambiar la resolución.')
                try:
                    self._session(mutation=True, admin=True)
                    self._send_json({'resolution': self.server.store.update_resolution(body)})
                finally:
                    self.server.sessions.slot.release()
            elif self.path == "/api/limits":
                with self.server.store.lock:
                    self._session(mutation=True, admin=True)
                    result = auth.update_limits(body)
                self._send_json({"limits": result})
            elif self.path == "/api/models/activate":
                if self.server.library:
                    if not self.server.sessions.slot.acquire(False):raise ModelBusy('Jarvis ya tiene una operación activa.')
                    try:
                        self._session(mutation=True,admin=True)
                        self._send_json(self.server.library.create(owner,{'id':body.get('operation_id'),'action':'activate','arguments':{'model':body.get('profile')}}),202)
                    finally:self.server.sessions.slot.release()
                    return
                provider = self.server.coordinator.provider
                if not hasattr(provider, "activate"):
                    raise ValueError("fake-test no activa modelos reales.")
                if not self.server.sessions.slot.acquire(blocking=False):
                    raise ModelBusy("Terminar o cancelar la operación activa antes de cambiar el modelo global.")
                try:
                    self._session(mutation=True, admin=True)
                    args = (body.get("profile"), body["operation_id"]) if "operation_id" in body else (body.get("profile"),)
                    self._send_json(provider.activate(*args), 202)
                finally:
                    self.server.sessions.slot.release()
            elif self.path in ('/api/admin/model-library/operations','/api/admin/model-library/cancel'):
                if not self.server.library:raise LibraryError('library_not_configured',503)
                if self.path.endswith('/cancel'):
                    if not isinstance(body,dict) or set(body)!={'id'}:raise LibraryError('operation_contract')
                    self._send_json(self.server.library.cancel(owner,body['id']))
                else:
                    if body.get('action')=='activate':
                        if not self.server.sessions.slot.acquire(False):raise ModelBusy('Jarvis ya tiene una operación activa.')
                        try:self._send_json(self.server.library.create(owner,body),202)
                        finally:self.server.sessions.slot.release()
                    else:self._send_json(self.server.library.create(owner,body),202)
            elif self.path == "/api/chat":
                if type(body.get('web_requested', False)) is not bool:
                    raise ValueError('web_requested debe ser booleano.')
                result = self.server.sessions.chat(self.server.coordinator, body.get("message"), owner,
                                                   lambda: self._guard(token), body.get('web_requested', False))
                payload = asdict(result)
                payload["usage"] = {"prompt_tokens": payload.pop("prompt_tokens"), "completion_tokens": payload.pop("completion_tokens")}
                self._send_json({**payload, "truncated": result.finish_reason == "length",
                                 "profile": self.server.coordinator.model_profile})
            elif self.path == "/api/cancel":
                self._send_json({"cancelled": self.server.sessions.cancel(body.get("request_id"), owner)})
            elif self.path == "/api/conversations":
                self._send_json(self.server.sessions.owned(owner).create(body.get("title", "Nueva conversación")), 201)
            elif self.path.startswith("/api/conversations/"):
                parts = self.path.strip("/").split("/")
                if len(parts) != 4:
                    raise ConversationNotFound("Conversación no encontrada.")
                repository = self.server.sessions.owned(owner)
                repository.get(parts[2])
                action = parts[3]
                if action == 'transport':
                    if set(body) != {'submission_id','event'}:
                        raise ValueError('Diagnóstico de transporte inválido.')
                    self._send_json({'recorded':repository.transport_event(parts[2], body['submission_id'], body['event'])})
                elif action == "delete":
                    self.server.sessions.delete(parts[2], owner)
                    self.server.voice.cancel_conversation(owner, parts[2])
                    self.server.recognition.cancel_conversation(owner, parts[2])
                    self._send_json({"deleted": True})
                elif action == "options":
                    self._send_json(repository.update_options(parts[2], body))
                elif action == "reset-options":
                    self._send_json(repository.reset_options(parts[2]))
                elif action == 'reset-task':
                    if body:
                        raise ValueError('Nueva tarea no acepta argumentos.')
                    self.server.sessions.reset_task(parts[2], owner)
                    self._send_json({'reset': True})
                elif action == "stream":
                    if type(body.get("continue", False)) is not bool or type(body.get("web_requested", False)) is not bool:
                        raise ValueError("continue y web_requested deben ser booleanos.")
                    if not body.get("continue", False):
                        message = body.get("message")
                        if not isinstance(message, str) or not message.strip() or len(message.encode("utf-8")) > 4096:
                            raise ValueError("Mensaje no vacío y máximo 4 KiB requerido.")
                    self._stream(self.server.sessions.transport.stream(parts[2], body.get("message"), body.get("continue", False),
                                                            body.get("web_requested", False), owner, lambda: self._guard(token),
                                                            body.get('submission_id'), body.get('clarification'), body.get('input')))
                else:
                    raise ConversationNotFound("Conversación no encontrada.")
            else:
                self._send_json({"error": "No encontrado."}, 404)
        except (AuthError, ValueError, ModelError, VoiceError, RecognitionError, InterruptedError) as error:
            self._failure(error)
