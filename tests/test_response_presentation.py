import unittest
import unicodedata
from unittest.mock import Mock
from uuid import uuid4

from jarvis.presentation import presented, MODEL_LABEL, WEATHER_LABEL
from jarvis.voice.service import spoken
from jarvis.voice.base import VoiceError
import test_voice as fixtures


class PresentationTest(unittest.TestCase):
    def test_exact_legacy_headers_only(self):
        content = 'No puedo confirmar ese dato. Mañana: mínima 7,5 °C. El año próximo no.'
        for label in (MODEL_LABEL, WEATHER_LABEL):
            self.assertEqual(presented(label+':\n'+content), (content, label))
            self.assertNotIn(label, spoken(label+':\n'+content))
            self.assertIn('No puedo confirmar', spoken(label+':\n'+content))
            for quote in ('> '+label+':\n'+content, '«'+label+':»', content+'\n'+label+':'):
                self.assertEqual(presented(quote)[0], quote)

    def test_unicode_and_empty_readable_content(self):
        text = unicodedata.normalize('NFD', 'Mañana hará frío. El año próximo. ¡No se ha confirmado lluvia!')
        self.assertEqual(presented(text)[0], unicodedata.normalize('NFC', text))
        self.assertIn('año', spoken(text))
        for text in (MODEL_LABEL+':\n', MODEL_LABEL+':\n```python\nx()\n```', WEATHER_LABEL+':'):
            with self.assertRaises(VoiceError) as error:
                spoken(text)
            self.assertEqual(error.exception.code, 'voice_no_readable_text')


class SavedPresentationTest(unittest.TestCase):
    setUp = fixtures.SpeechApiTest.setUp
    stop = fixtures.SpeechApiTest.stop
    call = fixtures.SpeechApiTest.call
    conversation = fixtures.SpeechApiTest.conversation
    voice = fixtures.SpeechApiTest.voice
    saved = fixtures.SpeechApiTest.saved
    def test_legacy_projection_and_audio_never_rewrite_or_bypass_owner(self):
        body = self.saved()
        repo = self.server.sessions.owned(self.users['alice'])
        text = MODEL_LABEL+':\nNo puedo confirmar lluvia. Mañana, año próximo: 7,5 °C.'
        repo.response(body['message_id'], text, 'complete', 'stop')
        before = repo.get(body['conversation_id'])
        message = before['messages'][-1]
        self.assertEqual(message['content'], text)
        self.assertNotIn(MODEL_LABEL, message['display_content'])
        self.assertEqual(message['presentation_label'], MODEL_LABEL)
        provider = self.server.voice.provider = Mock(synthesize=Mock(return_value=fixtures.audio()))
        self.assertEqual(self.voice(body, self.alice)[0], 200)
        self.assertNotIn(MODEL_LABEL, provider.synthesize.call_args.args[0])
        self.assertIn('No puedo confirmar', provider.synthesize.call_args.args[0])
        self.assertEqual(repo.get(body['conversation_id']), before)
        self.assertEqual(self.voice({**body, 'request_id': str(uuid4())}, self.bob)[0], 404)
