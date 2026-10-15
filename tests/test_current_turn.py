import copy
import json
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from jarvis.core.task import task
from jarvis.core.turn_intent import reusable
from jarvis.core.adaptive import Resolver, weather_check
from jarvis.tools.weather import explicit_arguments, weather_plan
from jarvis.tools.contracts import search_plan
from test_adaptive_core import Decisions
from test_task_continuity import forecast
import test_adaptive_sessions as api
from jarvis.models.base import ModelDelta
from jarvis.core.decision_schema import decision_schema
from jarvis.models.local import LocalProvider


def decision(tool='answer', **fields):
    return {'relation': 'continue', 'need': 'resolved need', 'goal': 'conversation' if tool == 'answer' else 'weather',
            'tool': tool, 'arguments': {}, **fields}


class CurrentTurnTest(unittest.TestCase):
    def test_local_adapters_send_coordinator_schema_not_chat_or_native_tool_call(self):
        from jarvis.models.base import ModelRequest
        for profile in ('qwen2.5-1.5b-instruct-q4_k_m', 'qwen35-4b-hauhaucs-q4km'):
            p = LocalProvider(profile_id=profile)
            schema = decision_schema('context')
            payload = p._payload(ModelRequest('test', 'request', purpose='context', response_schema=schema))
            self.assertEqual(payload['response_format'], {'type': 'json_object', 'schema': schema})
            self.assertNotIn('response_format', p._payload(ModelRequest('test', 'Hola')))
            self.assertNotIn('tools', payload)
        self.assertIsNone(decision_schema('evaluate'))

    def run_cycle(self, message, prior, proposal, execute=None, **kwargs):
        provider = Decisions([proposal])
        execute = execute or Mock(side_effect=lambda action, _: forecast(action['arguments']))
        resolver = Resolver(provider, execute, Mock(), lambda: None, Mock(),
                            {'steps': 3, 'queries': 3, 'inferences': 3}, 'test', time.monotonic()+5)
        list(resolver.run(message, {'task': prior} if prior else {}, **kwargs))
        return resolver, provider, execute

    def test_explicit_city_date_override_formally_valid_wrong_model_arguments(self):
        prior = task('Mañana en Bruselas', 'weather', {'location': 'Bruselas, BE', 'day_offset': 1})
        message = 'Necesito actualizar la previsión para pasado mañana en Leuven, Belgium'
        r, _, execute = self.run_cycle(message, prior,
                                      decision('weather', arguments={'location': 'Bruselas, BE', 'day_offset': 0}))
        args = execute.call_args.args[0]['arguments']
        self.assertEqual(args, {'location': 'Leuven, Belgium', 'day_offset': 2})
        self.assertEqual(r.task['need'], message)
        self.assertEqual(r.task['argument_provenance'], {'location': 'explicit', 'day_offset': 'explicit'})
        self.assertEqual(r.task['original_request'], prior['need'])

    def test_city_change_keeps_date_and_old_evidence_cannot_answer_new_city(self):
        prior = task('Previsión mañana', 'weather', {'location': 'Bruselas, BE', 'day_offset': 1})
        prior['evidence'] = forecast(prior['resolved_arguments'])
        r, _, execute = self.run_cycle('¿Y en Lovaina, Bélgica?', prior,
                                      decision('weather', arguments={'location': 'Bruselas, BE'}))
        self.assertEqual(execute.call_args.args[0]['arguments'], {'location': 'Lovaina, Bélgica', 'day_offset': 1})
        self.assertNotIn('Bruselas', json.dumps(r.last['data']))

    def test_advice_and_acknowledgement_reuse_owned_facts_without_query(self):
        prior = task('Previsión mañana', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        prior['evidence'] = forecast(prior['resolved_arguments'])
        for message in ('¿Qué me recomiendas llevar puesto con esa previsión?', 'Gracias'):
            r, p, execute = self.run_cycle(message, prior, decision(goal='weather'))
            execute.assert_not_called()
            self.assertEqual(r.outcome, 'answer')
            self.assertEqual(r.composition['current_request'], message)
            self.assertIn('forecast_evidence', r.composition)
            self.assertEqual(r.budget.counts['queries'], 0)
        # Even an inappropriate weather proposal must compose for the current need,
        # not equate the API's success with completing an advice request.
        r, _, execute = self.run_cycle('¿Qué ropa me recomiendas?', prior,
                                      decision('weather', arguments=prior['resolved_arguments']))
        execute.assert_not_called()
        self.assertEqual(r.outcome, 'answer')

    def test_stale_future_wrong_location_evidence_not_reused(self):
        prior = task('previsión', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        prior['evidence'] = forecast(prior['resolved_arguments'])
        with patch('jarvis.core.turn_intent.time.time', return_value=time.time()+601):
            self.assertIsNone(reusable(prior))
            r, provider, _ = self.run_cycle('¿Qué ropa me recomiendas?', prior, decision())
            self.assertNotIn('available_evidence', provider.requests[0].message)
            self.assertNotIn('forecast_evidence', r.composition)
        with patch('jarvis.core.turn_intent.time.time', return_value=time.time()-10):
            self.assertIsNone(reusable(prior))
        wrong = copy.deepcopy(prior['evidence'])
        wrong['data']['identity']['name'] = 'Bruselas'
        self.assertEqual(weather_check({'arguments': prior['resolved_arguments']}, wrong), 'date_or_location_mismatch')

    def test_time_never_part_of_location_and_country_qualifiers_preserved(self):
        for name in ('Leuven, Belgium', 'Lovaina, Bélgica', 'Leuven, BE', 'Bogotá, Colombia'):
            for text in (f'¿Qué tiempo hará para mañana en {name}?', f'¿Qué tiempo hará en {name} mañana?'):
                self.assertEqual(weather_plan(text)['arguments'], {'location': name, 'day_offset': 1})
        self.assertEqual(explicit_arguments('¿Y el viernes en Leuven, BE?')['weekday'], 4)

    def test_permission_is_not_search_requirement(self):
        for mode in ('automatic', 'requested'):
            self.assertIsNone(search_plan('Escribe una historia sobre mi familia', mode, True))
            self.assertIsNotNone(search_plan('Busca noticias de NASA', mode, True))


class CurrentTurnApiTest(unittest.TestCase):
    setUp = api.AdaptiveApiTest.setUp
    stop = api.AdaptiveApiTest.stop
    call = api.AdaptiveApiTest.call
    conversation = api.AdaptiveApiTest.conversation
    enable = api.AdaptiveApiTest.enable
    run_turn = api.AdaptiveApiTest.run_turn

    def test_answer_is_terminal_after_failed_search_no_legacy_query(self):
        self.enable()
        p = self.server.sessions.provider = Decisions([{'goal': 'conversation', 'tool': 'answer', 'arguments': {}}])
        p.stream = Mock(return_value=(d for d in [ModelDelta('Historia terminada.'), ModelDelta('', 'stop', 100, 5)]))
        tools = self.server.sessions.tools = Mock(execute=Mock(return_value={'read': [], 'errors': ['captcha']}))
        cid = self.conversation(self.alice)
        # Exact #40 integration reproduction, independently of new fast routing.
        with patch('jarvis.core.sessions.search_plan', return_value={'tool': 'search', 'query': 'historia', 'url': None}):
            events = self.run_turn(cid, 'Escribe una historia')
        self.assertEqual(tools.execute.call_count, 1)
        tools.query.assert_not_called()
        self.assertIn('Historia terminada.', ''.join(e.get('text', '') for e in events))
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(p.stream.call_args.args[0].turns[-1].content, 'Escribe una historia')

    def test_creative_clarification_and_actual_model_context(self):
        self.enable()
        cid = self.conversation(self.alice)
        self.server.sessions.provider = Decisions([{'goal': 'conversation', 'tool': 'clarify', 'arguments': {'question': '¿Para quién?'}}])
        tools = self.server.sessions.tools = Mock()
        self.run_turn(cid, 'Escribe un cuento')
        p = self.server.sessions.provider = Decisions([decision()])
        p.stream = Mock(return_value=(d for d in [ModelDelta('Un cuento para tu hija.'), ModelDelta('', 'stop', 120, 6)]))
        self.run_turn(cid, 'Para mi hija de siete años')
        request = p.stream.call_args.args[0]
        payload = '\n'.join(t.content for t in request.turns)
        self.assertIn('Escribe un cuento', payload)
        self.assertIn('¿Para quién?', payload)
        self.assertEqual(request.turns[-1].content, 'Para mi hija de siete años')
        tools.execute.assert_not_called()
        tools.query.assert_not_called()
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0], 404)

    def test_two_anonymized_conversations_reload_and_actual_composition(self):
        from scripts.evaluate_current_turn import ControlledTools
        from jarvis.core.sessions import Sessions
        self.enable()
        corpus = json.loads((Path(__file__).parent / 'fixtures/current-turn-corpus.json').read_text(encoding='utf-8'))
        tools = ControlledTools()
        for sequence in corpus['conversations']:
            cid = self.conversation(self.alice)
            for number, case in enumerate(sequence['turns'], 1):
                # Formally valid but wrong: a stale city/date or schema-example need.
                proposal = decision('weather', arguments={'location': 'Bruselas, BE', 'day_offset': 0}) if (
                    sequence['id'] == 'weather-advice' and number in (2, 7, 8)) else decision()
                if sequence['id'] == 'creative-continuity' and number == 1:
                    proposal = {k: v for k, v in proposal.items() if k not in ('relation', 'need')}
                provider = Decisions([proposal])
                def stream(request):
                    provider.requests.append(request)
                    yield ModelDelta('Consejo o cuento sintético para este turno, no una previsión repetida.')
                    yield ModelDelta(finish_reason='stop', prompt_tokens=100, completion_tokens=20)
                provider.stream = stream
                self.server.sessions = Sessions(self.server.store, provider, tools, self.server.auth)
                before = len(tools.actions)
                events = self.run_turn(cid, case['message'])
                self.assertEqual(events[-1]['finish_reason'], 'stop', (sequence['id'], number))
                saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
                self.assertNotEqual(saved['task_context']['need'], 'resolved need')
                if sequence['id'] == 'weather-advice':
                    if number in (2, 7, 8):
                        self.assertNotIn('Bruselas', str(saved['web_runs'][-1]['evidence']['data']))
                    if number in (4, 5, 6):
                        self.assertEqual(len(tools.actions), before)
                        sent = next(r for r in provider.requests if r.purpose == 'chat')
                        self.assertEqual(sent.turns[-1].content, case['message'])
                        self.assertIn('forecast_evidence', sent.turns[-2].content)
                    if number == 10:
                        self.assertEqual(provider.requests, [])
                else:
                    self.assertEqual(len(tools.actions), before)
                self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0], 404)
