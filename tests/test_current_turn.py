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


def chat(provider, text='Respuesta generada completa, sin límite universal de frases.'):
    def stream(request):
        provider.requests.append(request)
        yield ModelDelta(text)
        yield ModelDelta(finish_reason='stop', prompt_tokens=100, completion_tokens=40)
    provider.stream = Mock(side_effect=stream)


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
        self.assertIsInstance(decision_schema('evaluate'), dict)

    def run_cycle(self, message, prior, proposal, execute=None, **kwargs):
        provider = Decisions([proposal])
        execute = execute or Mock(side_effect=lambda action, _: forecast(action['arguments']))
        resolver = Resolver(provider, execute, Mock(), lambda: None, Mock(),
                            {'steps': 3, 'queries': 3, 'inferences': 3}, 'test', time.monotonic()+5)
        list(resolver.run(message, {'task': prior} if prior else {}, **kwargs))
        return resolver, provider, execute

    def test_schema_forbids_ambiguous_execution_and_conflicting_dates(self):
        for variant in decision_schema('context')['oneOf']:
            fields = variant['properties']
            self.assertEqual(next(iter(fields)), 'request_kind')
            if fields['tool']['const'] != 'clarify':
                self.assertNotIn('ambiguous', fields['relation']['enum'])
            if fields['tool']['const'] == 'weather':
                for arguments in fields['arguments']['oneOf']:
                    self.assertFalse({'date', 'weekday'} <= set(arguments['properties']))
                    self.assertFalse(arguments['additionalProperties'])
                    if 'date' in arguments['properties']:
                        self.assertEqual(arguments['properties']['date']['pattern'], '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')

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

    def test_weather_delivery_is_not_equated_with_tool_success(self):
        prior = task('Previsión mañana', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        for delivery, expected in (('data', 'answer'), ('compose', 'answer')):
            r, _, _ = self.run_cycle('Quería decir hoy en Leuven, BE', prior,
                decision('weather', delivery=delivery, arguments={'location': 'Bruselas', 'day_offset': 1}))
            self.assertEqual(r.task['resolved_arguments'], {'location': 'Leuven, BE', 'day_offset': 0})
            self.assertEqual(r.outcome, expected)

    def test_changed_date_cannot_answer_with_previous_forecast_or_model_numbers(self):
        prior = task('Previsión mañana en Leuven', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        prior['evidence'] = forecast(prior['resolved_arguments'])
        for delivery, response in (('data', None), ('compose', 'Mañana habrá 80 % de lluvia.')):
            r, p, execute = self.run_cycle('Quería decir hoy en Leuven, BE', prior,
                decision('weather', delivery=delivery, arguments={'location': 'Bruselas', 'day_offset': 1},
                         **({'response': response} if response is not None else {})))
            if response is not None:
                execute.assert_not_called()
                self.assertIn('inline_disabled', str(r.trace))
                continue
            self.assertEqual(execute.call_args.args[0]['arguments']['day_offset'], 0)
            self.assertEqual(execute.call_count, 1)
            self.assertEqual(r.budget.counts, {'steps': 1, 'queries': 1, 'inferences': 1})
            self.assertIsNone(r.draft)
            self.assertEqual(p.requests[0].turns[-1].content, 'Quería decir hoy en Leuven, BE')
            self.assertEqual(r.outcome, 'answer')

    def test_answer_is_terminal_even_with_wrong_weather_hypothesis(self):
        prior = task('¿Qué tiempo hará mañana en Leuven, BE?', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        r, _, execute = self.run_cycle('Inventa un diálogo para mañana en Leuven, BE.', prior,
            decision(goal='weather'))
        execute.assert_not_called()
        self.assertEqual(r.outcome, 'answer')

    def test_cross_domain_context_does_not_inherit_search_arguments(self):
        prior = task('Busca novedades de NASA', 'general', {'query': 'NASA', 'url': None})
        r, _, execute = self.run_cycle('¿Y el tiempo de hoy en Lovaina?', prior,
            decision('weather', delivery='data', arguments={'location': 'Lovaina', 'day_offset': 0}))
        self.assertEqual(execute.call_args.args[0]['arguments'], {'location': 'Lovaina', 'day_offset': 0})
        self.assertIn('Lovaina', r.composition['forecast_evidence']['data']['location'])

    def test_explicit_arguments_do_not_authorize_data_only_completion(self):
        messages = ('¿Qué ropa me aconsejas para mañana en Leuven, BE?',
                    'Compara alternativas de transporte para mañana en Leuven, BE.',
                    'Explica los efectos del clima de mañana en Leuven, BE.',
                    'Redacta una recomendación para mañana en Leuven, BE.')
        for message in messages:
            with self.subTest(message=message):
                r, p, execute = self.run_cycle(message, None, {'goal': 'weather', 'tool': 'weather', 'delivery': 'data',
                    'arguments': {'location': 'Bruselas', 'day_offset': 0}})
                self.assertEqual(r.outcome, 'answer')
                self.assertIsNone(r.reply)
                self.assertFalse(r.data_allowed)
                self.assertEqual(execute.call_args.args[0]['arguments'], {'location': 'Leuven, BE', 'day_offset': 1})
                self.assertEqual(r.composition['current_request'], message)
                self.assertIn('"data_delivery_allowed": false', p.requests[0].message)

    def test_model_data_only_proposal_cannot_finish_advice_without_data_request(self):
        prior = task('Previsión mañana', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        prior['evidence'] = forecast(prior['resolved_arguments'])
        for message in ('Voy a salir caminando temprano; adapta el consejo.', 'Gracias'):
            r, p, execute = self.run_cycle(message, prior, decision('weather', delivery='data',
                arguments={'location': 'Leuven, BE', 'day_offset': 1}))
            execute.assert_not_called()
            self.assertIsNone(r.reply)
            self.assertEqual(r.outcome, 'answer')
            self.assertIn('"data_delivery_allowed": false', p.requests[0].message)


class CurrentTurnApiTest(unittest.TestCase):
    setUp = api.AdaptiveApiTest.setUp
    stop = api.AdaptiveApiTest.stop
    call = api.AdaptiveApiTest.call
    conversation = api.AdaptiveApiTest.conversation
    enable = api.AdaptiveApiTest.enable
    run_turn = api.AdaptiveApiTest.run_turn

    def test_protocol_and_content_are_separate_and_do_not_execute_tools(self):
        self.enable()
        p = self.server.sessions.provider = Decisions([{'goal': 'conversation', 'tool': 'answer', 'arguments': {},
                                                       'response': None}])
        chat(p, 'Un cuento breve, alegre y con final feliz.')
        tools = self.server.sessions.tools = Mock()
        cid = self.conversation(self.alice)
        events = self.run_turn(cid, 'Inventa un cuento para una niña de siete años')
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.alice)[1]['web_runs'][-1]['evidence']['resolution']['counts']['inferences'], 2)
        self.assertIn('Un cuento breve', ''.join(e.get('text', '') for e in events))
        p.stream.assert_called_once()
        self.assertEqual([r.purpose for r in p.requests], ['plan', 'chat'])
        self.assertIsNone(p.requests[-1].response_schema)
        tools.execute.assert_not_called()
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertEqual(saved['messages'][-1]['status'], 'complete')
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0], 404)

    def test_separate_weather_advice_gets_matching_facts_and_user_quotes(self):
        from scripts.evaluate_current_turn import ControlledTools
        self.enable()
        self.server.sessions.tools = ControlledTools()
        cid = self.conversation(self.alice)
        self.run_turn(cid, '¿Qué tiempo hará mañana en Leuven, BE?')
        proposal = decision(goal='weather', response=None)
        p = self.server.sessions.provider = Decisions([proposal])
        chat(p, 'Lleva una chaqueta y un paraguas; es un consejo, no una observación.')
        before = len(self.server.sessions.tools.actions)
        events = self.run_turn(cid, '¿Qué ropa me recomiendas?')
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(len(self.server.sessions.tools.actions), before)
        evidence = self.call('/api/conversations/'+cid, actor=self.alice)[1]['web_runs'][-1]['evidence']
        self.assertEqual(evidence['resolution']['counts']['inferences'], 2)
        self.assertIn('"temperature_2m_min": 7', p.requests[0].message)
        self.assertIn('user_turns', p.requests[0].message)
        self.assertEqual(p.requests[0].turns[-1].content, '¿Qué ropa me recomiendas?')
        self.assertIn('"2026-', p.requests[0].message)
        self.assertEqual(evidence['resolution']['counts']['queries'], 0)

    def test_inline_draft_does_not_bypass_action_validation(self):
        self.enable()
        p = self.server.sessions.provider = Decisions([{'goal': 'conversation', 'tool': 'answer',
                'arguments': {'url': 'http://127.0.0.1'}, 'response': 'This must not be published.'}])
        cid = self.conversation(self.alice)
        events = self.run_turn(cid, 'Respuesta sin herramientas')
        self.assertEqual(events[-1]['finish_reason'], 'error')
        self.assertNotIn('This must not be published', ''.join(e.get('text', '') for e in events))

    def test_content_sampling_and_manual_budget_do_not_include_protocol(self):
        self.enable()
        p = self.server.sessions.provider = Decisions([{'goal': 'conversation', 'tool': 'answer',
                'arguments': {}, 'response': None}])
        chat(p)
        self.assertEqual(self.call('/api/preferences', {'temperature': .4, 'seed': 123,
                'top_p': .8, 'top_k': 20, 'min_p': .1, 'length_mode': 'manual', 'manual_tokens': 192}, self.alice)[0], 200)
        cid = self.conversation(self.alice)
        self.assertEqual(self.call('/api/conversations/'+cid+'/options', {'temperature': .6}, self.alice)[0], 200)
        self.assertEqual(self.run_turn(cid, 'Inventa un cuento')[-1]['finish_reason'], 'stop')
        self.assertEqual(p.requests[-1].sampling,
                {'temperature': .6, 'seed': 123, 'top_p': .8, 'top_k': 20, 'min_p': .1})
        self.assertEqual(p.requests[-1].max_tokens, 192)
        self.assertEqual(p.requests[0].sampling['temperature'], 0)
        self.assertNotIn('60 palabras', p.requests[-1].message)

    def test_owned_user_restrictions_survive_reload_and_are_not_assistant_text(self):
        from jarvis.core.sessions import Sessions
        self.enable()
        cid = self.conversation(self.alice)
        messages = ['Inventa un cuento para mi familia.',
                    'Para una niña de siete años, sin animales y con final alegre.', 'Hazlo más breve.',
                    'Corrección: conserva sin animales, pero cambia el final alegre por uno abierto.']
        for index, message in enumerate(messages):
            p = Decisions([{'goal': 'conversation', 'tool': 'answer', 'arguments': {},
                            **({'relation': 'continue'} if index else {})}])
            chat(p, 'Texto asistente sin ninguna de las restricciones del usuario.')
            self.server.sessions = Sessions(self.server.store, p, Mock(), self.server.auth)
            self.assertEqual(self.run_turn(cid, message)[-1]['finish_reason'], 'stop')
        generation = '\n'.join(t.content for t in p.requests[-1].turns)
        for message in messages:
            self.assertIn(message, generation)
        self.assertEqual([r.purpose for r in p.requests], ['chat'])
        self.assertEqual([t.content for t in p.requests[-1].turns if t.role == 'user'], messages)
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0], 404)
        # Native history retains old messages as history, never as a JSON task
        # instruction replacing the latest request. Semantic adherence is GGUF QA.
        p = self.server.sessions.provider = Decisions([decision(relation='replace')])
        chat(p)
        self.run_turn(cid, 'Ahora explica cómo funciona un reloj mecánico.')
        p = self.server.sessions.provider = Decisions([decision()])
        chat(p)
        self.run_turn(cid, 'Con más detalle, por favor.')
        self.assertEqual([r.purpose for r in p.requests], ['chat'])
        self.assertEqual(p.requests[-1].turns[-1].content, 'Con más detalle, por favor.')
        self.assertFalse(any('original_request' in t.content for t in p.requests[-1].turns))
        self.assertNotIn('sin animales', '\n'.join(t.content for t in p.requests[-1].turns))

    def test_disabled_inline_cannot_publish_unrequested_model_draft(self):
        self.enable()
        p = self.server.sessions.provider = Decisions([{'goal': 'conversation', 'tool': 'answer',
                'arguments': {}, 'response': 'Este borrador no debe publicarse.'}])
        self.call('/api/preferences', {'length_mode': 'manual', 'manual_tokens': 64}, self.alice)
        cid = self.conversation(self.alice)
        events = self.run_turn(cid, 'Inventa un cuento')
        self.assertEqual(events[-1]['finish_reason'], 'error')
        self.assertNotIn('Este borrador', ''.join(e.get('text', '') for e in events))
        evidence = self.call('/api/conversations/'+cid, actor=self.alice)[1]['web_runs'][-1]['evidence']
        self.assertIn('inline_disabled', str(evidence['resolution']))
        self.assertEqual(p.requests[0].sampling['temperature'], 0)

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
                if saved['task_context'] is not None:
                    self.assertNotEqual(saved['task_context']['need'], 'resolved need')
                else:
                    self.assertEqual(saved['web_runs'][-1]['evidence']['route']['kind'], 'conversation')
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
