"""No transcript history or audio retention; same owner/session as chat."""
from collections import OrderedDict
import base64
import binascii
import os
import threading
import time
from uuid import UUID
from jarvis.i18n import using

from jarvis.recognition.base import RecognitionError
from jarvis.recognition.whisper import Whisper, MAX_AUDIO_BYTES, audio_duration


def identifier(value):
    if not isinstance(value, str) or len(value) != 36 or str(UUID(value)) != value:
        raise ValueError('Identificador de reconocimiento inválido.')
    return value


class RecognitionService:
    def __init__(self, sessions, provider=None):
        self.sessions = sessions
        directory = os.getenv('JARVIS_RECOGNITION_DIR')
        self.provider = provider if provider is not None else Whisper(directory) if directory else None
        self.lock, self.slot = threading.Lock(), threading.Lock()
        self.active, self.cancelled = None, OrderedDict()

    def settings(self, owner):
        self.sessions.owned(owner)
        return {'availability':'configured' if self.provider else 'unavailable', 'engine':'whisper.cpp',
                'language':self.sessions.auth.languages(owner)['response'] if self.sessions.auth else 'es',
                'model':'base multilingüe', 'max_audio_seconds':30, 'timeout_seconds':60}

    def cancel(self, owner, request_id=None):
        with self.lock:
            if request_id:
                self.cancelled[(owner,request_id)] = time.monotonic()+65
                while len(self.cancelled) > 128:
                    self.cancelled.popitem(last=False)
            if self.active and self.active['owner'] == owner and (not request_id or self.active['id'] == request_id):
                self.active['cancel'].set()
                return True
        return False

    def cancel_conversation(self, owner, conversation):
        with self.lock:
            if self.active and self.active['owner'] == owner and self.active.get('conversation') == conversation:
                self.active['cancel'].set()
                return True
        return False

    def transcribe(self, owner, body, guard):
        if set(body) != {'request_id','conversation_id','audio'}:
            raise ValueError('Solicitud de reconocimiento inválida.')
        key = identifier(body['request_id'])
        self.sessions.owned(owner).get(body['conversation_id'])
        encoded = body['audio']
        if not isinstance(encoded,str) or len(encoded) > ((MAX_AUDIO_BYTES+2)//3)*4:
            raise RecognitionError('recognition_audio_limit',413)
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            raise RecognitionError('recognition_invalid_audio',400) from None
        audio_duration(raw)
        guard()
        if not self.provider:
            raise RecognitionError('recognition_unavailable')
        if not self.slot.acquire(blocking=False):
            raise RecognitionError('recognition_busy',429)
        cancel = threading.Event()
        try:
            with self.lock:
                if self.cancelled.get((owner,key),0) > time.monotonic():
                    cancel.set()
                self.active = {'owner':owner,'id':key,'cancel':cancel,'conversation':body['conversation_id']}
            locale = self.sessions.auth.languages(owner)['response'] if self.sessions.auth else 'es'
            with using(locale):
                result = self.provider.transcribe(raw,time.monotonic()+60,guard,cancel)
            guard()
            if cancel.is_set():
                raise RecognitionError('recognition_cancelled',409)
            return result
        finally:
            with self.lock:
                self.active = None
            self.slot.release()
