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

from jarvis.voice.base import VoiceError
from jarvis.voice.piper import Piper
from jarvis.presentation import presented


PREVIEW = 'No se ha confirmado lluvia. El 15 de octubre de 2026, mínima 7,5 grados Celsius y máxima 14 grados Celsius. Probabilidad de lluvia: 40 por ciento.'


def spoken(text):
    text = presented(text)[0]
    # Strip presentation, not semantic uncertainty, numbers or negations.
    text = re.sub(r'```[\s\S]*?(?:```|$)', '', text)
    text = re.sub(r'`[^`]*`', '', text)
    text = re.sub(r'\[([^\]]+)\]\(https?://[^)]+\)', r'\1', text)
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'^\s*[#>*]+\s*', '', text, flags=re.M)
    text = text.replace('**', '').replace('__', '').replace('[[', '').replace(']]', '')
    text = text.replace('\u00b0C', ' grados Celsius').replace('km/h', ' kilómetros por hora').replace('%', ' por ciento')
    text = ' '.join(text.split())
    if any(ord(c) < 32 for c in text):
        raise VoiceError('voice_invalid_text', 400)
    if not text:
        raise VoiceError('voice_no_readable_text', 400)
    if len(text) > 6000:
        raise VoiceError('voice_text_limit', 413)
    return text


class VoiceService:
    def __init__(self, sessions, provider=None):
        self.sessions, self.store = sessions, sessions.store
        directory = os.getenv('JARVIS_VOICE_DIR')
        self.provider = provider if provider is not None else Piper(directory) if directory else None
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
        return {'preferences': prefs, 'engine': 'Piper / davefx (es_ES)',
                'availability': 'configured' if self.provider else 'unavailable',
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

    def synthesize(self, owner, body, guard):
        repository = self.sessions.owned(owner)
        identifier = body.get('request_id')
        if not isinstance(identifier, str) or len(identifier) != 36 or str(UUID(identifier)) != identifier:
            raise ValueError('Identificador de voz inválido.')
        if set(body) == {'request_id', 'preview'} and body['preview'] is True:
            text = PREVIEW
        elif set(body) == {'request_id', 'conversation_id', 'message_id'}:
            if type(body['message_id']) is not int:
                raise ValueError('Mensaje de voz inválido.')
            conversation = repository.get(body['conversation_id'])
            message = next((m for m in conversation['messages'] if m['id'] == body['message_id']), None)
            if not message or message['role'] != 'assistant' or message['status'] != 'complete' or message['finish_reason'] != 'stop':
                raise VoiceError('voice_saved_response_required', 400)
            text = spoken(message['content'])
        else:
            raise ValueError('Solicitud de voz inválida.')
        guard()
        if not self.provider:
            raise VoiceError('voice_unavailable')
        if not self.slot.acquire(blocking=False):
            raise VoiceError('voice_busy', 429)
        cancel = threading.Event()
        try:
            with self.lock:
                if self.cancelled.get((owner, identifier), 0) > time.monotonic():
                    cancel.set()
                self.active = {'owner': owner, 'id': identifier, 'cancel': cancel}
            result = self.provider.synthesize(text, time.monotonic()+60, guard, cancel)
            guard()
            if cancel.is_set():
                raise VoiceError('voice_cancelled', 409)
            return result
        finally:
            with self.lock:
                self.active = None
            self.slot.release()
