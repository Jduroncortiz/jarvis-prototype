from datetime import datetime, timezone
import json
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import test_multiuser as fixtures
from jarvis.auth import AuthStore
from jarvis.i18n import RESPONSE_LANGUAGE, effective, using
from jarvis.models.base import ModelRequest
from jarvis.models.local import LocalProvider
from jarvis.state import StateStore
from jarvis.tools.clock import ClockTool
from jarvis.tools.execution import Cache, Engine
from jarvis.tools.weather import Weather, explicit_arguments, forecast_only
from jarvis.voice.service import spoken
from test_weather_tools import GEO, forecast


class LanguageApiTest(unittest.TestCase):
    setUp = fixtures.MultiuserTest.setUp
    stop = fixtures.MultiuserTest.stop
    call = fixtures.MultiuserTest.call
    conversation = fixtures.MultiuserTest.conversation

    def test_independent_preferences_defaults_validation_reload_and_authorization(self):
        self.assertEqual(self.call('/api/languages', actor=self.alice)[1]['languages'], {'ui':'es','response':'es'})
        for value in ({'ui':'en','response':'de'}, {'ui':'en'}, {'ui':'en','response':'es','owner':self.users['bob']}):
            self.assertEqual(self.call('/api/languages', value, self.alice)[0], 400)
        self.assertEqual(self.call('/api/languages', {'ui':'en','response':'es'}, {**self.alice,'X-CSRF-Token':'bad'})[0], 403)
        self.call('/api/languages', {'ui':'en','response':'es'}, self.alice)
        self.call('/api/languages', {'ui':'es','response':'en'}, self.bob)
        reloaded = AuthStore(StateStore(self.directory.name))
        self.assertEqual(reloaded.languages(self.users['alice']), {'ui':'en','response':'es'})
        self.assertEqual(reloaded.languages(self.users['bob']), {'ui':'es','response':'en'})
        self.assertEqual(self.call('/api/session', actor=self.alice)[1]['languages']['ui'], 'en')
        status, data, _ = self.call('/api/admin/users', {}, self.alice)
        self.assertEqual(status, 403)
        self.assertEqual(data['error'], 'Administrator permission required.')

    def test_stream_legacy_chat_explicit_override_and_saved_history_not_translated(self):
        cid = self.conversation(self.alice)
        text = 'El año próximo: no son siete, sino dos. Mañana hará frío.'
        self.call(f'/api/conversations/{cid}/stream', {'message':text}, self.alice)
        before = self.call(f'/api/conversations/{cid}', actor=self.alice)[1]['messages']
        self.call('/api/languages', {'ui':'en','response':'en'}, self.alice)
        after = self.call(f'/api/conversations/{cid}', actor=self.alice)[1]['messages']
        self.assertEqual(before, after)
        status, events, _ = self.call(f'/api/conversations/{cid}/stream', {'message':'Write a brief poem.'}, self.alice)
        self.assertEqual(status, 200)
        self.assertIn('Test mode:', ''.join(e.get('text','') for e in events))
        saved = self.call(f'/api/conversations/{cid}', actor=self.alice)[1]
        self.assertEqual(saved['web_runs'][-1]['evidence']['response_language'], 'en')
        direct = self.call('/api/chat', {'message':'Say hello.'}, self.alice)[1]
        self.assertIn('Test mode:', direct['reply'])
        _, events, _ = self.call(f'/api/conversations/{cid}/stream', {'message':'Responde en español: hola.'}, self.alice)
        self.assertIn('Modo de prueba:', ''.join(e.get('text','') for e in events))
        self.assertEqual(self.call('/api/languages', actor=self.bob)[1]['languages']['response'], 'es')
        self.assertEqual(RESPONSE_LANGUAGE.get(), 'es')

    def test_missing_english_voice_never_uses_spanish(self):
        from test_voice import SpeechApiTest
        self.call('/api/languages', {'ui':'en','response':'en'}, self.alice)
        spanish = self.server.voice.provider = Mock()
        self.server.voice.english = None
        status, _, _ = SpeechApiTest.voice(self, {'request_id':str(uuid4()),'preview':True}, self.alice)
        self.assertEqual(status, 503)
        spanish.synthesize.assert_not_called()

    def test_saved_voice_language_survives_preference_change(self):
        from test_voice import SpeechApiTest, audio
        cid = self.conversation(self.alice)
        repo = self.server.sessions.owned(self.users['alice'])
        _, mid = repo.begin_turn(cid,'English response','synthetic-language')
        repo.response(mid,'No rain. Minimum 7.5 °C.','complete','stop')
        repo.evidence(cid,'synthetic-language',{'response_language':'en'})
        english = self.server.voice.english = Mock(synthesize=Mock(return_value=audio()))
        spanish = self.server.voice.provider = Mock()
        status, _, _ = SpeechApiTest.voice(self,{'request_id':str(uuid4()),'conversation_id':cid,'message_id':mid},self.alice)
        self.assertEqual(status,200)
        self.assertIn('7.5 degrees Celsius',english.synthesize.call_args.args[0])
        spanish.synthesize.assert_not_called()

    def test_recognition_uses_owner_language_without_shared_mutation(self):
        import base64
        from test_recognition import wav
        from jarvis.recognition.base import Transcript
        seen=[]
        def transcribe(*args):
            seen.append(RESPONSE_LANGUAGE.get())
            return Transcript('Synthetic test',.01,1)
        self.server.recognition.provider=Mock(transcribe=Mock(side_effect=transcribe))
        self.call('/api/languages',{'ui':'es','response':'en'},self.alice)
        for actor in (self.alice,self.bob):
            cid=self.conversation(actor)
            body={'request_id':str(uuid4()),'conversation_id':cid,'audio':base64.b64encode(wav()).decode()}
            self.assertEqual(self.call('/api/recognition',body,actor)[0],200)
        self.assertEqual(seen,['en','es'])
        self.assertEqual(RESPONSE_LANGUAGE.get(),'es')


class LanguageContractsTest(unittest.TestCase):
    def test_both_model_adapters_preserve_native_roles_and_user_override(self):
        for profile in ('qwen2.5-1.5b-instruct-q4_k_m','qwen35-4b-hauhaucs-q4km'):
            provider = LocalProvider(profile_id=profile)
            with using('en'):
                payload = provider._payload(ModelRequest('test','Translate into Spanish: tomorrow.'))
            self.assertIn('Default response language: English', payload['messages'][0]['content'])
            self.assertNotIn('Responde en español correcto', payload['messages'][0]['content'])
            self.assertEqual(payload['messages'][-1]['content'], 'Translate into Spanish: tomorrow.')
        self.assertEqual(effective('es','Respond in English: hello.'),'en')
        self.assertEqual(effective('en','Traduce al español: tomorrow.'),'es')

    def test_clock_weather_and_units_are_localized_not_numbers_or_negations(self):
        now = lambda: datetime(2026,1,1,12,tzinfo=timezone.utc)
        with using('en'):
            result = ClockTool(now).answer('What time is it in Brussels?')
            self.assertIn('Local server clock.', result['reply'])
            self.assertEqual(result['zone'], 'Europe/Brussels')
            self.assertEqual(explicit_arguments('What will the weather be tomorrow in Brussels, BE?'),
                             {'location':'Brussels, BE','day_offset':1})
            self.assertTrue(forecast_only('What will the weather be tomorrow in Brussels, BE?'))
            with patch('jarvis.tools.weather.api_json', side_effect=[{'results':[GEO]},forecast()]) as api:
                weather = Weather(Cache(),now).execute({'location':'Bruselas','day_offset':1},Mock(),'alice')
            self.assertIn('language=en',api.call_args_list[0].args[1])
            self.assertIn('Forecast for',weather['reply'])
            self.assertIn('Minimum 2 °C; maximum 9 °C',weather['reply'])
            self.assertIn('light rain',weather['reply'])
        self.assertEqual(spoken('No rain: 7.5 °C, 21 km/h, 0 %.','en'),
                         'No rain: 7.5 degrees Celsius, 21 kilometres per hour, 0 percent.')
        self.assertIn('año',spoken('El an\u0303o próximo no hará frío.'))

    def test_tool_language_contract_is_validated_and_scoped(self):
        engine = Engine()
        payload = {'partition':'a'*64,'request_id':str(uuid4()),'tool':'weather',
                   'arguments':{'location':None,'day_offset':1},'seconds':2,'language':'en'}
        result = engine.execute(payload)
        self.assertIn('Specify the city',result['reply'])
        self.assertEqual(RESPONSE_LANGUAGE.get(),'es')
        with self.assertRaises(ValueError):
            engine.execute({**payload,'language':'arbitrary'})


if __name__ == '__main__':
    unittest.main()
