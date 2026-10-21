from http.client import HTTPConnection
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4
import wave

import test_multiuser as fixtures
from jarvis.voice.base import Audio, VoiceError
from jarvis.voice.piper import Piper, verify
from jarvis.voice.service import VoiceService, spoken


def audio():
    output = io.BytesIO()
    with wave.open(output, 'wb') as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(22050)
        wav.writeframes(b'\0\0'*2205)
    return Audio(output.getvalue(), .01, .1)


class SpeechApiTest(unittest.TestCase):
    setUp = fixtures.MultiuserTest.setUp
    stop = fixtures.MultiuserTest.stop
    call = fixtures.MultiuserTest.call
    conversation = fixtures.MultiuserTest.conversation

    def voice(self, body, actor, headers_only=False):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
        encoded=json.dumps(body)
        headers=dict(actor)
        if headers_only:headers['Content-Length']=str(len(encoded.encode()))
        try:
            connection.request('POST', '/api/voice', None if headers_only else encoded, headers)
            response = connection.getresponse()
            return response.status, response.read(), response.getheader('Server-Timing')
        finally:
            connection.close()

    def saved(self):
        cid = self.conversation(self.alice)
        repo = self.server.sessions.owned(self.users['alice'])
        _, mid = repo.begin_turn(cid, 'prevision', 'test')
        repo.response(mid, 'No se confirma lluvia. Minima 7,5 grados C; maxima 14 grados C.', 'complete', 'stop')
        return {'request_id': str(uuid4()), 'conversation_id': cid, 'message_id': mid}

    def test_owner_saved_response_csrf_origin_and_no_text_mutation(self):
        body = self.saved()
        provider = self.server.voice.provider = Mock(synthesize=Mock(return_value=audio()))
        for actor in (self.bob, self.admin):
            self.assertEqual(self.voice(body, actor)[0], 404)
        # Header rejection is prior to reads; unread bodies race with TCP close on Windows.
        self.assertEqual(self.voice(body, {**self.alice, 'X-CSRF-Token': 'bad'},headers_only=True)[0], 403)
        self.assertEqual(self.voice(body, {**self.alice, 'Origin': 'http://evil.example'},headers_only=True)[0], 403)
        before = self.call('/api/conversations/'+body['conversation_id'], actor=self.alice)[1]
        status, content, timing = self.voice(body, self.alice)
        self.assertEqual(status, 200)
        self.assertTrue(content.startswith(b'RIFF'))
        self.assertIn('tts;', timing)
        self.assertIn('No se confirma', provider.synthesize.call_args.args[0])
        self.assertEqual(before, self.call('/api/conversations/'+body['conversation_id'], actor=self.alice)[1])
        provider.synthesize.side_effect = VoiceError('voice_unavailable')
        self.assertEqual(self.voice({**body, 'request_id': str(uuid4())}, self.alice)[0], 503)
        self.assertEqual(before, self.call('/api/conversations/'+body['conversation_id'], actor=self.alice)[1])

    def test_preferences_private_persistent_and_provider_independent(self):
        self.assertFalse(self.call('/api/voice/settings', actor=self.alice)[1]['preferences']['auto'])
        prefs = {'auto': True, 'speed': 1.25}
        self.assertEqual(self.call('/api/voice/settings', prefs, self.alice)[0], 200)
        self.assertEqual(self.call('/api/voice/settings', actor=self.bob)[1]['preferences']['speed'], 1)
        reloaded = VoiceService(self.server.sessions)
        self.assertEqual(reloaded.settings(self.users['alice'])['preferences'], prefs)
        for invalid in ({'auto': True, 'speed': 5}, {'auto': 'true', 'speed': 1}, {'auto': False, 'speed': True}):
            self.assertEqual(self.call('/api/voice/settings', invalid, self.alice)[0], 400)
        from jarvis.models.local import LocalProvider
        body = self.saved()
        self.server.voice.provider = Mock(synthesize=Mock(return_value=audio()))
        for profile in ('qwen2.5-1.5b-instruct-q4_k_m', 'qwen35-4b-hauhaucs-q4km'):
            self.server.sessions.provider = LocalProvider(profile_id=profile)
            self.assertEqual(self.voice({**body, 'request_id': str(uuid4())}, self.alice)[0], 200)
            self.assertEqual(reloaded.settings(self.users['alice'])['preferences'], prefs)

    def test_disabling_account_cancels_active_speech_without_changing_text(self):
        body = self.saved()
        started = threading.Event()
        def synthesize(text, deadline, check, cancelled):
            started.set()
            while not cancelled.wait(.01):
                check()
            raise VoiceError('voice_cancelled', 409)
        self.server.voice.provider = Mock(synthesize=Mock(side_effect=synthesize))
        results = []
        worker = threading.Thread(target=lambda: results.append(self.voice(body, self.alice)))
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            status, _, _ = self.call('/api/admin/users/'+self.users['alice'], {'enabled': False}, self.admin)
            self.assertEqual(status, 200)
        finally:
            self.server.voice.cancel(self.users['alice']); worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertNotEqual(results[0][0], 200)
        self.assertFalse(self.server.voice.slot.locked())
        with self.server.store.connect() as db:
            self.assertIn('No se confirma', db.execute('SELECT content FROM messages WHERE id=?', (body['message_id'],)).fetchone()[0])

    def test_cancel_isolation_busy_revocation_and_release(self):
        body = self.saved()
        started = threading.Event()
        def synthesize(text, deadline, check, cancel):
            started.set()
            while not cancel.wait(.01):
                check()
            raise VoiceError('voice_cancelled', 409)
        self.server.voice.provider = Mock(synthesize=Mock(side_effect=synthesize))
        results = []
        worker = threading.Thread(target=lambda: results.append(self.voice(body, self.alice)))
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertFalse(self.call('/api/voice/cancel', {'request_id': body['request_id']}, self.bob)[1]['cancelled'])
            self.assertEqual(self.voice({'request_id': str(uuid4()), 'preview': True}, self.bob)[0], 429)
            self.assertTrue(self.call('/api/voice/cancel', {'request_id': body['request_id']}, self.alice)[1]['cancelled'])
        finally:
            self.server.voice.cancel(self.users['alice'])
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertFalse(self.server.voice.slot.locked())
        self.server.voice.provider = Mock(synthesize=Mock(return_value=audio()))
        self.assertEqual(self.voice({'request_id': str(uuid4()), 'preview': True}, self.alice)[0], 200)
        self.call('/api/logout', {}, self.alice)
        self.assertEqual(self.voice(body, self.alice,headers_only=True)[0], 401)

    def test_pending_foreign_message_and_arbitrary_text_denied(self):
        body = self.saved()
        self.server.voice.provider = Mock(synthesize=Mock(return_value=audio()))
        for invalid in ({**body, 'message_id': 999999}, {**body, 'text': 'inject'},
                        {**body, 'message_id': True}, {'request_id': str(uuid4()), 'preview': False}):
            self.assertEqual(self.voice(invalid, self.alice)[0], 400)
        self.server.sessions.owned(self.users['alice']).response(body['message_id'], 'partial', 'pending')
        self.assertEqual(self.voice(body, self.alice)[0], 400)
        self.server.voice.provider.synthesize.assert_not_called()


class SpeechAdapterTest(unittest.TestCase):
    def test_text_preserves_units_negation_uncertainty_and_strips_presentation(self):
        text = spoken('**No** puedo confirmar lluvia. 7,5 \u00b0C; 40 %; 18 km/h.\n```python\nsecret()\n```\nhttps://example.org/long')
        self.assertIn('No puedo confirmar', text)
        for unit in ('7,5', 'grados Celsius', 'por ciento', 'kilómetros por hora'):
            self.assertIn(unit, text)
        self.assertNotIn('secret', text)
        self.assertNotIn('https', text)
        with self.assertRaises(VoiceError): spoken('x'*6001)

    def test_altered_or_missing_artifact_never_launches(self):
        with tempfile.TemporaryDirectory() as directory, patch('jarvis.voice.piper.subprocess.Popen') as popen:
            for name in ('missing', 'changed'):
                manifest = {'files': [{'name': name, 'size': 1, 'sha256': '0'*64}]}
                if name == 'changed':
                    (Path(directory)/name).write_bytes(b'x')
                with patch('jarvis.voice.piper.MANIFEST') as path:
                    path.read_text.return_value = json.dumps(manifest)
                    with self.assertRaises(VoiceError):
                        Piper(directory).synthesize('No', time.monotonic()+1, lambda: None, threading.Event())
            popen.assert_not_called()

    def test_deadline_cancel_cleanup_recovery_no_abandoned_child_or_timer(self):
        real = subprocess.Popen
        children = []
        mode = ['slow']
        def launch(command, **kwargs):
            child = real([sys.executable, str(Path(__file__).parent/'fixtures/voice_child.py'), mode[0], *command[-2:]], **kwargs)
            children.append(child)
            return child
        before = set(Path(tempfile.gettempdir()).glob('jarvis-voice-*'))
        with patch('jarvis.voice.piper.verify', return_value=Path('verified.onnx')), patch('jarvis.voice.piper.subprocess.Popen', side_effect=launch):
            start = time.monotonic()
            with self.assertRaises(VoiceError) as error:
                Piper('.').synthesize('No', start+.1, lambda: None, threading.Event())
            self.assertEqual(error.exception.code, 'voice_timeout')
            self.assertLess(time.monotonic()-start, 1.1)  # 100ms deadline + explicit 1s Windows reap tolerance.
            cancel = threading.Event()
            timer = threading.Timer(.1, cancel.set)
            timer.start()
            try:
                with self.assertRaises(VoiceError) as error:
                    Piper('.').synthesize('No', time.monotonic()+2, lambda: None, cancel)
                self.assertEqual(error.exception.code, 'voice_cancelled')
            finally:
                timer.cancel(); timer.join()
            mode[0] = 'ok'
            self.assertTrue(Piper('.').synthesize('No', time.monotonic()+3, lambda: None, threading.Event()).content.startswith(b'RIFF'))
        self.assertTrue(all(c.poll() is not None for c in children))
        self.assertEqual(before, set(Path(tempfile.gettempdir()).glob('jarvis-voice-*')))
        self.assertFalse(timer.is_alive())
