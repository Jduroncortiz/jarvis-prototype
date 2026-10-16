from datetime import datetime, timezone
import json
import unicodedata
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from jarvis.core.sessions import Sessions
from jarvis.core.task import task, select
from jarvis.models.base import ModelResponse, ModelDelta
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.models.profiles import load_profile
from jarvis.tools.catalog import validate
from jarvis.tools.execution import Cache
from jarvis.tools.places import place
from jarvis.tools.weather import Weather
from jarvis.voice.service import spoken
import test_adaptive_sessions as fixtures
from test_adaptive_core import Decisions
from test_task_continuity import forecast
from test_weather_tools import GEO


LEUVEN = {**GEO, 'id': 2792482, 'name': 'Lovaina', 'country': 'Bélgica', 'feature_code': 'PPL'}
OPTIONS = [{'name': 'Lovaina', 'country': 'Bélgica', 'country_code': 'BE', 'place_id': 2792482,
            'aliases': ['Lovaina', 'Leuven'], 'region': 'Flandes'},
           {'name': 'Lovaina', 'country': 'Otro país', 'country_code': 'XX', 'place_id': 12345}]


class PlaceTest(unittest.TestCase):
    def test_exact_alias_beats_approximate_subordinate_and_road_not_first(self):
        weather = Weather(Cache())
        entries = [{**LEUVEN, 'id': 2783612, 'name': 'Wilsele', 'feature_code': 'PPLX'},
                   {**LEUVEN, 'id': 2792479, 'name': 'Leuvenstraat'}, LEUVEN,
                   {**LEUVEN, 'id': 9999, 'name': 'Leuven', 'feature_code': 'ST'}]
        with patch('jarvis.tools.weather.api_json', side_effect=[{'results': entries},
                   {'results': [{**e, 'name': 'Leuven' if e['id'] == LEUVEN['id'] else e['name']} for e in entries]}]) as api:
            chosen, choices = weather.geocode('Leuven, Bélgica', Mock(), 'alice')
        self.assertEqual(chosen['id'], 2792482)
        self.assertEqual(choices, [])
        self.assertEqual(api.call_count, 2)
        self.assertIn('Leuven', chosen['aliases'])
        self.assertIsNone(place(entries[-1]))

    def test_other_names_and_conflicting_identity_do_not_borrow_alias(self):
        weather = Weather(Cache())
        city = {**LEUVEN, 'id': 123, 'name': 'Nueva Ciudad'}
        with patch('jarvis.tools.weather.api_json', side_effect=[{'results': [city]},
                   {'results': [{**city, 'name': 'New City', 'longitude': 88}]}]):
            chosen, choices = weather.geocode('New City', Mock(), 'alice')
        self.assertIsNone(chosen)
        self.assertEqual(choices[0]['match'], 'approximate')
        with patch('jarvis.tools.weather.api_json', side_effect=[{'results': [city]},
                   {'results': [{**city, 'name': 'New City'}]}]):
            chosen, _ = weather.geocode('New City', Mock(), 'bob')
        self.assertEqual(chosen['id'], 123)

    def test_multiple_exact_aliases_are_ambiguous_across_countries(self):
        weather = Weather(Cache())
        dutch = {**LEUVEN, 'id': 456, 'name': 'Leuven', 'country': 'Holanda', 'country_code': 'NL'}
        with patch('jarvis.tools.weather.api_json', side_effect=[{'results': [dutch, LEUVEN]},
                   {'results': [dutch, {**LEUVEN, 'name': 'Leuven'}]}]):
            chosen, choices = weather.geocode('Leuven', Mock(), 'alice')
        self.assertIsNone(chosen)
        self.assertEqual({c['place_id'] for c in choices}, {2792482, 456})

    def test_conflicting_duplicate_identity_is_rejected_not_first_wins(self):
        from jarvis.tools.web import WebError
        with patch('jarvis.tools.weather.api_json', return_value={'results': [LEUVEN, {**LEUVEN, 'longitude': 12}]}):
            with self.assertRaisesRegex(WebError, 'weather_conflicting_identity'):
                Weather(Cache()).geocode('Lovaina, Bélgica', Mock(), 'alice')

    def test_model_cannot_propose_geographic_identity_or_coordinates(self):
        for extra in ({'place_id': 2792482}, {'latitude': 50}, {'url': 'http://localhost'}):
            with self.assertRaises(ValueError):
                validate({'tool': 'weather', 'arguments': {'location': 'Lovaina', 'day_offset': 1, **extra}}, 'weather')

    def test_general_structured_options_not_a_collection_of_phrases(self):
        action = {'tool': 'search', 'arguments': {'query': 'NASA Artemis', 'url': None}}
        saved = task('Información actual', 'general', {}, pending={'question': '¿Qué tema?',
                     'choices': [{'label': 'Misión lunar', 'aliases': ['Artemis'], 'action': action}]})
        choice = select(saved, 'Artemis')
        self.assertEqual(choice['action'], action)
        self.assertEqual(select(saved, '', {k: choice[k] for k in ('task_id', 'option_id')}), choice)

    def test_legacy_option_text_needs_fresh_geocoding_not_inference(self):
        saved = task('Previsión de mañana', 'weather', {'location': 'Leuven', 'day_offset': 1},
                     pending={'question': '¿Qué ubicación?', 'choices': [
                         {'name': 'Lovaina', 'country': 'Bélgica'}, {'name': 'Wilsele', 'country': 'Bélgica'}]})
        selected = select(saved, 'Lovaina, Bélgica')
        self.assertEqual(selected['action']['arguments'], {'location': 'Lovaina, Bélgica', 'day_offset': 1})
        self.assertNotIn('place_id', selected)

    def test_tomorrow_is_anchored_before_reload_across_local_midnight(self):
        instant = datetime(2026, 1, 1, 22, 59, tzinfo=timezone.utc).timestamp()
        saved = task('Previsión de mañana', 'weather', {'location': 'Leuven', 'day_offset': 1}, now=instant,
                     pending={'question': '¿Qué ubicación?', 'choices': [
                         {**OPTIONS[0], 'timezone': 'Europe/Brussels'}]})
        reloaded = json.loads(json.dumps(saved))
        selected = select(reloaded, 'Lovaina, Bélgica')
        self.assertEqual(selected['action']['arguments']['date'], '2026-01-02')
        self.assertEqual(selected['action']['arguments']['day_offset'], 1)

    def test_context_payload_is_minimal_and_never_contains_option_ids(self):
        import time
        from jarvis.core.adaptive import PortableDecider, Budget
        from jarvis.tools.catalog import CATALOG
        saved = task('Previsión de mañana', 'weather', {'location': 'Leuven', 'day_offset': 1},
                     pending={'question': '¿Qué ubicación?', 'choices': OPTIONS})
        provider = Decisions([{'relation': 'ambiguous', 'need': 'weather', 'goal': 'weather', 'tool': 'clarify',
                               'arguments': {'question': '¿Qué ubicación?'}}])
        budget = Budget(time.monotonic()+5, {'inferences': 1}, lambda: None)
        PortableDecider(provider, budget, 'test', lambda _: None).call('context', {
            'request': 'Me refiero a ese lugar', 'private_task': saved, 'catalog': CATALOG})
        payload = provider.requests[0].message
        self.assertNotIn('PLAN schema', payload)
        self.assertNotIn('EVALUATE schema', payload)
        self.assertNotIn('option_id', payload)
        self.assertNotIn('place_id', payload)
        self.assertNotIn('latitude', payload)
        self.assertLess(len(payload.encode()), 3000)

    def test_nfc_tts_preserves_spanish_and_negations(self):
        for text in ('Mañana hará frío', 'El año próximo', 'mínima de siete grados',
                     'No se ha confirmado lluvia', '¿Qué ubicación? ¡Bélgica!', '7,5 °C'):
            output = spoken(unicodedata.normalize('NFD', text))
            self.assertTrue(unicodedata.is_normalized('NFC', output))
            if 'año' in text:
                self.assertIn('año', output)
                self.assertNotIn('ano', output)
            if text.startswith('No'):
                self.assertEqual(text, output)


class ClarificationApiTest(unittest.TestCase):
    setUp = fixtures.AdaptiveApiTest.setUp
    stop = fixtures.AdaptiveApiTest.stop
    call = fixtures.AdaptiveApiTest.call
    conversation = fixtures.AdaptiveApiTest.conversation
    enable = fixtures.AdaptiveApiTest.enable
    run_turn = fixtures.AdaptiveApiTest.run_turn

    def pending(self):
        self.enable()
        provider = self.server.sessions.provider = Decisions([])
        tools = self.server.sessions.tools = Mock()
        tools.execute.return_value = {'state': 'clarification', 'reply': '¿Qué ubicación?', 'choices': OPTIONS}
        cid = self.conversation(self.alice)
        self.run_turn(cid, 'Qué tiempó hará mañana en Leuven, Bélgica?')
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertEqual(provider.requests, [])
        return cid, saved['task_context'], tools

    def test_text_and_button_after_reload_zero_model_calls_and_keep_tomorrow(self):
        for button in (False, True):
            cid, pending, tools = self.pending()
            provider = Decisions([])
            provider.count_tokens = Mock(wraps=provider.count_tokens)
            provider.stream = Mock()
            tools.execute.side_effect = lambda action, *_, **kw: forecast(action['arguments'])
            self.server.sessions = Sessions(self.server.store, provider, tools, self.server.auth)
            choice = pending['pending']['choices'][0]
            body = {'message': unicodedata.normalize('NFD', 'Lovaina, Bélgica'), 'submission_id': str(uuid4())}
            if button:
                body['clarification'] = {k: choice[k] for k in ('task_id', 'option_id')}
            status, events, _ = self.call('/api/conversations/'+cid+'/stream', body, self.alice)
            self.assertEqual(status, 200)
            self.assertEqual(events[-1]['finish_reason'], 'stop')
            self.assertEqual(events[-1]['resolution']['counts']['inferences'], 0)
            self.assertEqual(next(e for e in reversed(events) if e['type'] == 'navigation')['choices'], [])
            self.assertEqual(provider.requests, [])
            provider.count_tokens.assert_not_called()
            provider.stream.assert_not_called()
            self.assertEqual(tools.execute.call_args.kwargs['place_id'], 2792482)
            self.assertEqual(tools.execute.call_args.args[0]['arguments']['day_offset'], 1)
            saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
            self.assertIsNone(saved['task_context']['pending'])
            self.assertEqual(saved['task_context']['need'], pending['need'])
            self.assertTrue(unicodedata.is_normalized('NFC', saved['messages'][-2]['content']))
            # Replay succeeds even after pending options are consumed.
            self.assertTrue(self.call('/api/conversations/'+cid+'/stream', body, self.alice)[1][-1]['replayed'])

    def test_manipulated_stale_and_other_owner_selections_rejected_before_execution(self):
        cid, pending, tools = self.pending()
        choice = pending['pending']['choices'][0]
        selection = {k: choice[k] for k in ('task_id', 'option_id')}
        body = {'message': 'selección', 'clarification': selection}
        path = '/api/conversations/'+cid+'/stream'
        for actor in (self.bob, self.admin):
            self.assertEqual(self.call(path, body, actor)[0], 404)
        for bad in ({**selection, 'option_id': str(uuid4())}, {**selection, 'task_id': str(uuid4())},
                    {**selection, 'latitude': 50}, {**selection, 'place_id': 123}):
            self.assertEqual(self.call(path, {**body, 'clarification': bad}, self.alice)[0], 400)
        tools.execute.assert_called_once()
        # A successfully validated change of topic invalidates old options.
        self.server.sessions.provider = Decisions([{'relation': 'replace', 'need': 'saludo',
            'goal': 'conversation', 'tool': 'answer', 'arguments': {}}])
        self.server.sessions.provider.stream = FakeDeterministicProvider().stream
        self.run_turn(cid, 'Hablemos de otro tema')
        self.assertEqual(self.call(path, body, self.alice)[0], 400)
        self.assertEqual(tools.execute.call_count, 1)

    def test_invalid_context_diagnostics_options_recoverable_both_profiles(self):
        decisions = [('broken JSON private-output', 'json_invalid'),
                     ({'relation': 'continue'}, 'schema_invalid'),
                     ({'relation': 'bad', 'need': 'weather', 'goal': 'weather', 'tool': 'weather', 'arguments': {}}, 'relation_invalid'),
                     ({'relation': 'continue', 'need': 'weather', 'goal': 'weather', 'tool': 'search',
                       'arguments': {'query': 'x', 'url': None}}, 'tool_incompatible'),
                     ({'relation': 'continue', 'need': 'weather', 'goal': 'weather', 'tool': 'weather',
                       'arguments': {'day_offset': True}}, 'arguments_invalid')]
        for profile in ('qwen2.5-1.5b-instruct-q4_k_m', 'qwen35-4b-hauhaucs-q4km'):
            for decision, reason in decisions:
                cid, pending, tools = self.pending()
                provider = Decisions([])
                provider.profile = load_profile(profile)
                provider.generate = Mock(return_value=ModelResponse('controlled', decision if isinstance(decision, str)
                                               else json.dumps(decision), 100, 20, 'stop'))
                self.server.sessions.provider = provider
                events = self.run_turn(cid, 'Me refiero a ese lugar')
                self.assertEqual(events[-1]['finish_reason'], 'error')
                saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
                self.assertEqual({k:v for k,v in saved['task_context'].items() if k not in ('progress', 'turn', 'updated')},
                                 {k:v for k,v in pending.items() if k not in ('progress', 'turn', 'updated')})
                self.assertEqual(saved['task_context']['progress']['counts']['inferences'], 1)
                evidence = saved['web_runs'][-1]['evidence']
                self.assertEqual(evidence['state'], 'failed')
                failure = next(e for e in evidence['resolution']['trace'] if e['kind'] == 'failure')
                self.assertEqual(failure['phase'], 'context' if reason in ('json_invalid','schema_invalid','relation_invalid') else 'arguments')
                self.assertEqual(failure['reason'], reason)
                self.assertNotIn('private-output', json.dumps(evidence))
                self.server.sessions.provider = Decisions([])
                tools.execute.side_effect = lambda action, *_, **kw: forecast(action['arguments'])
                self.assertEqual(self.run_turn(cid, 'Lovaina, Bélgica')[-1]['resolution']['counts']['inferences'], 0)

    def test_ambiguous_text_keeps_choices_without_model_or_tool(self):
        cid, pending, tools = self.pending()
        events = self.run_turn(cid, 'Lovaina')
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(tools.execute.call_count, 1)
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertEqual({k:v for k,v in saved['task_context'].items() if k != 'progress'},
                         {k:v for k,v in pending.items() if k != 'progress'})
        self.assertEqual(saved['web_runs'][-1]['evidence']['resolution']['task_status'], 'no_progress')

    def test_unicode_json_sqlite_and_sse_split_combining_sequence(self):
        provider = self.server.sessions.provider
        def stream(request):
            yield ModelDelta('¿Mañana? El an')
            yield ModelDelta('\u0303o próximo: mínima 7,5 °C. ¡No se ha confirmado lluvia!')
            yield ModelDelta(finish_reason='stop', prompt_tokens=10, completion_tokens=15)
        provider.stream = stream
        cid = self.conversation(self.alice)
        status, events, _ = self.call('/api/conversations/'+cid+'/stream',
            {'message': unicodedata.normalize('NFD', '¿Qué hará mañana, año próximo?')}, self.alice)
        self.assertEqual(status, 200)
        text = ''.join(e.get('text', '') for e in events if e['type'] == 'delta')
        expected = '¿Mañana? El año próximo: mínima 7,5 °C. ¡No se ha confirmado lluvia!'
        self.assertEqual(unicodedata.normalize('NFC', text), expected)
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertEqual(saved['messages'][-1]['content'], expected)
        with self.server.store.connect() as db:
            self.assertEqual(db.execute('SELECT content FROM messages WHERE id=?', (saved['messages'][-1]['id'],)).fetchone()[0], expected)
        self.assertEqual(spoken(expected), '¿Mañana? El año próximo: mínima 7,5 grados Celsius. ¡No se ha confirmado lluvia!')

    def test_existing_39_labels_use_zero_model_calls(self):
        cid, pending, tools = self.pending()
        pending.pop('id')
        pending['pending']['choices'] = [{'name': 'Lovaina', 'country': 'Bélgica', 'region': 'Flandes'},
                                          {'name': 'Wilsele', 'country': 'Bélgica', 'region': 'Flandes'}]
        self.server.sessions.owned(self.users['alice']).task_context(cid, pending)
        tools.execute.side_effect = lambda action, *_, **kw: forecast(action['arguments'])
        provider = self.server.sessions.provider
        provider.count_tokens = Mock(wraps=provider.count_tokens)
        events = self.run_turn(cid, 'Lovaina, Bélgica')
        self.assertEqual(events[-1]['resolution']['counts']['inferences'], 0)
        self.assertEqual(provider.requests, [])
        provider.count_tokens.assert_not_called()
        self.assertEqual(tools.execute.call_args.args[0]['arguments']['day_offset'], 1)

    def test_general_option_executes_saved_action_not_its_label(self):
        cid = self.conversation(self.alice)
        saved = task('Hora en zona seleccionada', 'clock', {}, pending={'question': '¿Qué zona?',
                     'choices': [{'label': 'Hora en Madrid', 'action': {
                         'tool': 'clock', 'arguments': {'message': 'Qué hora es en Europe/Brussels?'}}}]})
        self.server.sessions.owned(self.users['alice']).task_context(cid, saved)
        choice = saved['pending']['choices'][0]
        provider = self.server.sessions.provider
        provider.count_tokens = Mock(wraps=provider.count_tokens)
        with patch.object(provider, 'generate', side_effect=AssertionError('No inference')):
            events = self.call('/api/conversations/'+cid+'/stream', {'message': 'ignored',
                'clarification': {k: choice[k] for k in ('task_id','option_id')}}, self.alice)[1]
        self.assertEqual(events[-1]['resolution']['counts']['inferences'], 0)
        provider.count_tokens.assert_not_called()
        self.assertIn('Europe/Brussels', next(e['text'] for e in events if e['type']=='delta'))
