"""Owner authorization, private preferences and a zero-wait speech queue."""
from collections import OrderedDict
import json
import math
import os
import re
import threading
import time
import unicodedata
from uuid import UUID
from pathlib import Path
from jarvis.i18n import using

from jarvis.voice.base import VoiceError
from jarvis.voice.piper import Piper
from jarvis.presentation import presented
from jarvis.voice.segments import complete_segments


PREVIEW = 'No se ha confirmado lluvia. El 15 de octubre de 2026, mínima 7,5 grados Celsius y máxima 14 grados Celsius. Probabilidad de lluvia: 40 por ciento.'


def spoken(text, language='es', maximum=6000):
    text = unicodedata.normalize('NFC', presented(text)[0])
    # Strip presentation, not semantic uncertainty, numbers or negations.
    text = re.sub(r'```[\s\S]*?(?:```|$)', '', text)
    text = re.sub(r'`[^`]*`', '', text)
    text = re.sub(r'\[([^\]]+)\]\(https?://[^)]+\)', r'\1', text)
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'^\s*[#>*]+\s*', '', text, flags=re.M)
    text = text.replace('**', '').replace('__', '').replace('[[', '').replace(']]', '')
    units = (' degrees Celsius', ' kilometres per hour', ' percent') if language == 'en' else (' grados Celsius', ' kilómetros por hora', ' por ciento')
    text = text.replace('\u00b0C', units[0]).replace('km/h', units[1]).replace('%', units[2])
    text = ' '.join(text.split())
    if any(ord(c) < 32 for c in text):
        raise VoiceError('voice_invalid_text', 400)
    if not text:
        raise VoiceError('voice_no_readable_text', 400)
    if len(text) > maximum:
        raise VoiceError('voice_text_limit', 413)
    return text


class VoiceService:
    def __init__(self, sessions, provider=None):
        self.sessions, self.store = sessions, sessions.store
        directory = os.getenv('JARVIS_VOICE_DIR')
        self.provider = provider if provider is not None else Piper(directory) if directory else None
        manifest = json.loads((Path(__file__).resolve().parents[3]/'config'/'voice-en.json').read_text(encoding='utf-8'))
        # Injected providers are language-neutral test contracts, not an ES fallback.
        self.english = provider if provider is not None else Piper(directory, manifest) if directory else None
        self.lock, self.slot = threading.Lock(), threading.Lock()
        self.active, self.cancelled = None, OrderedDict()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS voice_preferences (owner_id TEXT PRIMARY KEY, version INTEGER NOT NULL CHECK(version=1), value TEXT NOT NULL)')

    def settings(self, owner, values=None):
        self.sessions.owned(owner)
        with self.store.connect() as db:
            row = db.execute('SELECT value FROM voice_preferences WHERE owner_id=?', (owner,)).fetchone()
            prefs = json.loads(row[0]) if row else {'auto': False, 'speed': 1.0}
            if values is not None:
                if not isinstance(values, dict) or set(values) != {'auto', 'speed'}:
                    raise ValueError('Preferencias de voz inválidas.')
                if (type(values['auto']) is not bool or type(values['speed']) not in (int, float)
                        or not math.isfinite(values['speed']) or not .75 <= values['speed'] <= 1.25):
                    raise ValueError('Preferencias de voz fuera de límites.')
                prefs = values
                db.execute('INSERT INTO voice_preferences VALUES(?,1,?) ON CONFLICT(owner_id) DO UPDATE SET value=excluded.value',
                           (owner, json.dumps(prefs)))
        locale = self.sessions.auth.languages(owner)['response'] if self.sessions.auth else 'es'
        provider = self.english if locale == 'en' else self.provider
        available = provider is not None
        if isinstance(provider, Piper):
            manifest = provider.manifest or json.loads((Path(__file__).resolve().parents[3]/'config'/'voice.json').read_text(encoding='utf-8'))
            available = all(not (Path(provider.directory)/f['name']).is_symlink() and (Path(provider.directory)/f['name']).is_file()
                            and (Path(provider.directory)/f['name']).stat().st_size == f['size'] for f in manifest['files'])
        return {'preferences': prefs, 'engine': 'Piper / ljspeech (en_US)' if locale == 'en' else 'Piper / davefx (es_ES)',
                'language': locale,
                'availability': 'configured' if available else 'unavailable',
                'limit_characters': 6000, 'timeout_seconds': 60}

    def cancel(self, owner, identifier=None):
        with self.lock:
            if identifier:
                self.cancelled[(owner, identifier)] = time.monotonic()+65
                while len(self.cancelled) > 128:
                    self.cancelled.popitem(last=False)
            active = self.active
            if active and active['owner'] == owner and (identifier is None or active['id'] == identifier):
                active['cancel'].set()
                return True
        return False

    def cancel_conversation(self, owner, conversation):
        with self.lock:
            if self.active and self.active['owner'] == owner and self.active.get('conversation') == conversation:
                self.active['cancel'].set()
                return True
        return False

    def _segments(self, owner, conversation, message_id):
        if type(message_id) is not int or message_id <= 0:
            raise ValueError('Mensaje de voz inválido.')
        message = self.sessions.owned(owner).message(conversation, message_id)
        if message['role'] != 'assistant':
            raise VoiceError('voice_saved_response_required', 400)
        try:
            text = spoken(message['content'], message['response_language'], maximum=20000)
        except VoiceError as error:
            if error.code != 'voice_no_readable_text':raise
            text = ''
        pieces = complete_segments(text, final=message['finish_reason'] == 'stop')
        if len(pieces) > 64:
            raise VoiceError('voice_segment_limit', 413)
        return message, pieces

    def segment_status(self, owner, conversation, message_id):
        message, pieces = self._segments(owner, conversation, message_id)
        return {'segment_count':len(pieces), 'terminal':message['status'] != 'pending',
                'finish_reason':message['finish_reason'], 'language':message['response_language'],
                'source_characters':len(message['content'])}

    def synthesize(self, owner, body, guard):
        repository = self.sessions.owned(owner)
        locale = self.sessions.auth.languages(owner)['response'] if self.sessions.auth else 'es'
        identifier = body.get('request_id')
        if not isinstance(identifier, str) or len(identifier) != 36 or str(UUID(identifier)) != identifier:
            raise ValueError('Identificador de voz inválido.')
        if set(body) == {'request_id', 'preview'} and body['preview'] is True:
            text = 'No rain has been confirmed. On 15 October 2026, a minimum of 7.5 degrees Celsius and a maximum of 14 degrees Celsius. Chance of rain: 40 percent.' if locale == 'en' else PREVIEW
        elif set(body) == {'request_id', 'conversation_id', 'message_id', 'segment_index'}:
            index = body['segment_index']
            if type(index) is not int or not 0 <= index < 64:
                raise ValueError('Segmento de voz inválido.')
            message, pieces = self._segments(owner, body['conversation_id'], body['message_id'])
            if index >= len(pieces):
                raise VoiceError('voice_segment_pending', 409)
            locale, text = message['response_language'], pieces[index]
            if len(text) > 6000:
                raise VoiceError('voice_text_limit', 413)
        elif set(body) == {'request_id', 'conversation_id', 'message_id'}:
            if type(body['message_id']) is not int:
                raise ValueError('Mensaje de voz inválido.')
            conversation = repository.get(body['conversation_id'])
            message = next((m for m in conversation['messages'] if m['id'] == body['message_id']), None)
            if not message or message['role'] != 'assistant' or message['status'] != 'complete' or message['finish_reason'] != 'stop':
                raise VoiceError('voice_saved_response_required', 400)
            evidence = next((r['evidence'] for r in conversation['web_runs'] if r['request_id'] == message['request_id']), {})
            locale = evidence.get('response_language', 'es')
            text = spoken(message['content'], locale)
        else:
            raise ValueError('Solicitud de voz inválida.')
        def check():
            guard()
            if body.get('conversation_id'):
                self.sessions.owned(owner).message(body['conversation_id'], body['message_id'])
        check()
        provider = self.english if locale == 'en' else self.provider
        if not provider:
            raise VoiceError('voice_unavailable')
        if not self.slot.acquire(blocking=False):
            raise VoiceError('voice_busy', 429)
        cancel = threading.Event()
        try:
            with self.lock:
                if self.cancelled.get((owner, identifier), 0) > time.monotonic():
                    cancel.set()
                self.active = {'owner': owner, 'id': identifier, 'cancel': cancel, 'conversation': body.get('conversation_id')}
            with using(locale):
                result = provider.synthesize(text, time.monotonic()+60, check, cancel)
            check()
            if cancel.is_set():
                raise VoiceError('voice_cancelled', 409)
            return result
        finally:
            with self.lock:
                self.active = None
            self.slot.release()
