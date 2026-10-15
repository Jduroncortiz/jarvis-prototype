import copy
from datetime import datetime, timezone, timedelta
import time
import unittest
from unittest.mock import Mock, patch

from jarvis.core.adaptive import Resolver
from jarvis.core.generation_context import generation_rows
from jarvis.core.sessions import Sessions
from jarvis.core.task import task
from jarvis.core.turn_intent import forecast_requirement
from jarvis.models.errors import ModelContextExceeded, ModelUnavailable
from test_adaptive_core import Decisions
import test_current_turn as current_tests
from test_current_turn import chat, decision
from test_task_continuity import forecast


def row(identifier, role, content, **fields):
    return {'id': identifier, 'role': role, 'content': content, 'status': 'complete', **fields}


class GenerationRowsTest(unittest.TestCase):
    def test_native_order_roles_no_duplicate_current_or_wrapper(self):
        rows = [row(1, 'user', 'Inventa un cuento.'), row(2, 'assistant', 'El cuento.'),
                row(3, 'user', 'Sin animales y con final alegre.'), row(4, 'assistant', 'El cuento revisado.'),
                row(5, 'user', 'Hazlo más breve.')]
        composition = {'user_turns': [{'message_id': i} for i in (1, 3, 5)]}
        selected, protected, _ = generation_rows({'messages': rows}, composition, 'r')
        self.assertEqual(selected, rows)
        self.assertEqual(protected, {1, 3, 5})
        self.assertNotIn('coordinator_context', str(selected))

    def test_replacement_does_not_carry_last_assistant_or_previous_user(self):
        rows = [row(1, 'user', 'Previsión mañana.'), row(2, 'assistant', 'La previsión antigua.'),
                row(3, 'user', 'Ahora inventa una historia en Leuven para mañana.')]
        selected, _, _ = generation_rows({'messages': rows}, {'user_turns': [{'message_id': 3}]}, 'r')
        self.assertEqual(selected, rows[-1:])

    def test_foreign_missing_or_reordered_ids_fail_closed(self):
        rows = [row(1, 'user', 'Uno'), row(2, 'assistant', 'Dos'), row(3, 'user', 'Tres')]
        for ids in ((9,), (3, 1), (2,), (1, 1), (None,)):
            with self.subTest(ids=ids), self.assertRaises(ModelContextExceeded):
                generation_rows({'messages': rows}, {'user_turns': [{'message_id': i} for i in ids]}, 'r')

    def test_old_forecast_assistant_cannot_leak_numbers_after_date_change_or_expiry(self):
        old = forecast({'location': 'Leuven, BE', 'day_offset': 1})
        current = forecast({'location': 'Leuven, BE', 'day_offset': 0})
        rows = [row(1, 'user', 'Mañana en Leuven'), row(2, 'assistant', 'Cifras de mañana.', request_id='old'),
                row(3, 'user', 'Quería decir hoy en Leuven, BE.')]
        composition = {'user_turns': [{'message_id': i} for i in (1, 3)], 'forecast_evidence': current}
        conversation = {'messages': rows, 'web_runs': [{'request_id': 'old', 'evidence': old}]}
        selected, protected, selection = generation_rows(conversation, composition, 'r')
        self.assertEqual(selection['omitted_assistant_ids'], [2])
        self.assertEqual([r['role'] for r in selected], ['user', 'assistant', 'user', 'user'])
        self.assertNotIn('Cifras de mañana.', selected[1]['content'])
        self.assertEqual(selected[-1], rows[-1])
        self.assertEqual(protected, {1, 2, 3, 'web:r'})
        old['data'] = copy.deepcopy(current['data'])
        old['sources'][0]['fetched_at'] = (datetime.now(timezone.utc)-timedelta(seconds=601)).isoformat()
        self.assertEqual(generation_rows(conversation, composition, 'r')[2]['omitted_assistant_ids'], [2])
        composition.pop('forecast_evidence')
        self.assertEqual(generation_rows(conversation, composition, 'r')[2]['omitted_assistant_ids'], [2])

    def test_matching_fresh_forecast_assistant_keeps_its_role(self):
        evidence = forecast({'location': 'Leuven, BE', 'day_offset': 1})
        rows = [row(1, 'user', 'Previsión'), row(2, 'assistant', 'Consejo anterior', request_id='old'), row(3, 'user', 'Adapta')]
        result = generation_rows({'messages': rows, 'web_runs': [{'request_id': 'old', 'evidence': evidence}]},
            {'user_turns': [{'message_id': i} for i in (1, 3)], 'forecast_evidence': evidence}, 'r')
        self.assertEqual(result[0][1], rows[1])


class SufficiencyTest(unittest.TestCase):
    def prior(self):
        previous = task('¿Qué tiempo hará mañana en Leuven, BE?', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        previous['evidence'] = forecast(previous['resolved_arguments'])
        return previous

    def cycle(self, message, previous, proposed, permit=None, limits=None):
        provider = Decisions([proposed])
        execute = Mock(side_effect=lambda a, _: forecast(a['arguments']))
        resolver = Resolver(provider, execute, permit or Mock(), lambda: None, Mock(),
                            limits or {'steps': 3, 'queries': 3, 'inferences': 3}, 'r', time.monotonic()+5)
        events = list(resolver.run(message, {'task': previous}))
        return resolver, provider, execute, events

    def test_exact_wrong_answer_compose_fetches_today_independent_of_hypothesis(self):
        for goal in ('weather', 'conversation'):
            with self.subTest(goal=goal):
                r, p, execute, _ = self.cycle('Quería decir hoy en Leuven, BE.', self.prior(),
                    decision(goal=goal, request_kind='respond', tool='answer', arguments={}, delivery='compose'))
                self.assertEqual(execute.call_count, 1)
                self.assertEqual(execute.call_args.args[0], {'tool': 'weather', 'arguments': {'location': 'Leuven, BE', 'day_offset': 0}})
                self.assertEqual(r.budget.counts, {'steps': 1, 'queries': 1, 'inferences': 1})
                self.assertEqual(r.outcome, 'answer')
                self.assertEqual(r.composition['forecast_evidence']['data']['date'], datetime.now(timezone.utc).date().isoformat())
                self.assertIn('required_weather_evidence', str(r.trace))

    def test_wrong_replace_cannot_erase_literal_correction_need(self):
        r, _, execute, _ = self.cycle('Me refería a hoy en Leuven, BE.', self.prior(),
                                     decision(goal='conversation', relation='replace', delivery='compose'))
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(r.task['resolved_arguments']['day_offset'], 0)
        self.assertEqual(r.task['original_request'], self.prior()['need'])

    def test_correction_frame_unicode_and_opening_punctuation_keep_same_arguments(self):
        for message in ('¿Quería decir hoy en Leuven, BE?', 'Corrección: hoy en Leuven, BE.',
                        '  Queri\u0301a decir hoy en Leuven, BE. '):
            with self.subTest(message=message):
                self.assertEqual(forecast_requirement(message, self.prior())['arguments'],
                                 {'location': 'Leuven, BE', 'day_offset': 0})

    def test_missing_authorization_blocks_data_not_replaced_by_generation(self):
        permit = Mock(side_effect=lambda a: (_ for _ in ()).throw(ModelUnavailable('disabled')) if a['tool'] == 'weather' else None)
        r, _, execute, events = self.cycle('Quería decir hoy en Leuven, BE.', self.prior(), decision(goal='weather', delivery='compose'), permit)
        execute.assert_not_called()
        self.assertIsNone(r.composition)
        self.assertEqual(events[-1]['state'], 'failed')
        self.assertIn('no usaré cifras de otra fecha', r.reply)

    def test_query_quota_cannot_be_bypassed_by_answer(self):
        r, _, execute, events = self.cycle('Quería decir hoy en Leuven, BE.', self.prior(), decision(delivery='compose'),
                                         limits={'steps': 3, 'queries': 0, 'inferences': 3})
        execute.assert_not_called()
        self.assertIsNone(r.composition)
        self.assertEqual(events[-1]['state'], 'failed')

    def test_stale_matching_day_is_fetched_again_not_composed_from_old_data(self):
        previous = self.prior()
        previous['evidence']['sources'][0]['fetched_at'] = (datetime.now(timezone.utc)-timedelta(seconds=601)).isoformat()
        r, _, execute, _ = self.cycle('Quería decir mañana en Leuven, BE.', previous, decision(delivery='compose'))
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(r.budget.counts['queries'], 1)

    def test_creative_request_with_same_place_and_date_does_not_require_data(self):
        previous = self.prior()
        for message in ('Inventa un diálogo para hoy en Leuven, BE.', 'Gracias',
                        'Quería decir: inventa un cuento para hoy en Leuven, BE.'):
            self.assertIsNone(forecast_requirement(message, previous))
            r, _, execute, _ = self.cycle(message, previous, decision(goal='weather', delivery='compose'))
            execute.assert_not_called()
            self.assertEqual(r.outcome, 'answer')


class GenerationApiTest(unittest.TestCase):
    setUp = current_tests.CurrentTurnApiTest.setUp
    stop = current_tests.CurrentTurnApiTest.stop
    call = current_tests.CurrentTurnApiTest.call
    conversation = current_tests.CurrentTurnApiTest.conversation
    enable = current_tests.CurrentTurnApiTest.enable
    run_turn = current_tests.CurrentTurnApiTest.run_turn

    def test_reload_keeps_user_roles_and_corrections_then_replace_excludes_old_assistant(self):
        self.enable()
        cid = self.conversation(self.alice)
        messages = ['Inventa un cuento para mi familia.', 'Sin animales y con final alegre.', 'Hazlo más breve.']
        for n, message in enumerate(messages):
            p = Decisions([decision() if n else {'goal': 'conversation', 'tool': 'answer', 'arguments': {}}])
            chat(p, 'Texto del asistente '+str(n))
            self.server.sessions = Sessions(self.server.store, p, Mock(), self.server.auth)
            self.assertEqual(self.run_turn(cid, message)[-1]['finish_reason'], 'stop')
        turns = p.requests[-1].turns
        self.assertEqual([(t.role, t.content) for t in turns], [
            ('user', messages[0]), ('assistant', 'Respuesta del modelo (sin verificación externa):\nTexto del asistente 0'),
            ('user', messages[1]), ('assistant', 'Respuesta del modelo (sin verificación externa):\nTexto del asistente 1'),
            ('user', messages[2])])
        p = self.server.sessions.provider = Decisions([decision(relation='replace')])
        chat(p, 'Tema nuevo')
        self.run_turn(cid, 'Ahora explica un reloj mecánico.')
        self.assertEqual([(t.role, t.content) for t in p.requests[-1].turns], [('user', 'Ahora explica un reloj mecánico.')])
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0], 404)

    def test_exact_today_answer_compose_integration_and_disabled_permission(self):
        from scripts.evaluate_current_turn import ControlledTools
        self.enable()
        tools = self.server.sessions.tools = ControlledTools()
        cid = self.conversation(self.alice)
        self.run_turn(cid, '¿Qué tiempo hará mañana en Leuven, BE?')
        for mode in ('automatic', 'disabled'):
            self.call('/api/preferences', {'web_mode': mode}, self.alice)
            p = self.server.sessions.provider = Decisions([decision(goal='weather', request_kind='respond', delivery='compose')])
            chat(p, 'Consejo basado en los datos de hoy.')
            before = len(tools.actions)
            events = self.run_turn(cid, 'Quería decir hoy en Leuven, BE.')
            if mode == 'automatic':
                self.assertEqual(events[-1]['finish_reason'], 'stop')
                self.assertEqual(len(tools.actions)-before, 1)
                self.assertEqual(tools.actions[-1]['action']['arguments']['day_offset'], 0)
                assistants = [t.content for t in p.requests[-1].turns if t.role == 'assistant']
                self.assertTrue(assistants)
                self.assertTrue(all('Metadato del coordinador' in t and '°C' not in t for t in assistants))
                self.assertIn('forecast_evidence', p.requests[-1].turns[-2].content)
            else:
                # Fresh owned data for today already exists; no external query
                # is required. The next test covers missing matching evidence.
                self.assertEqual(len(tools.actions), before)

    def test_disabled_with_no_matching_evidence_is_explicit_limit_without_model(self):
        from scripts.evaluate_current_turn import ControlledTools
        self.enable()
        self.server.sessions.tools = ControlledTools()
        cid = self.conversation(self.alice)
        self.run_turn(cid, '¿Qué tiempo hará mañana en Leuven, BE?')
        self.call('/api/preferences', {'web_mode': 'disabled'}, self.alice)
        p = self.server.sessions.provider = Decisions([])
        chat(p)
        events = self.run_turn(cid, 'Quería decir hoy en Leuven, BE.')
        self.assertEqual(events[-1]['finish_reason'], 'error')
        self.assertEqual(p.requests, [])
        p.stream.assert_not_called()
        self.assertIn('no usaré cifras de otra fecha', ''.join(e.get('text', '') for e in events))

    def test_token_pressure_omits_assistants_not_user_constraints(self):
        self.enable()
        cid = self.conversation(self.alice)
        repo = self.server.sessions.owned(self.users['alice'])
        first = repo.append(cid, 'user', 'Escribe un cuento sin animales.')
        repo.append(cid, 'assistant', 'Una respuesta muy extensa que se puede omitir.')
        saved = task('Escribe un cuento sin animales.', 'conversation', {})
        saved['start_message_id'] = first
        repo.task_context(cid, saved)
        p = self.server.sessions.provider = Decisions([decision()])
        p.count_tokens = lambda turns, *_: 2000 if any(t.role == 'assistant' for t in turns) else 100
        chat(p)
        self.assertEqual(self.run_turn(cid, 'Hazlo breve y conserva la negación.')[-1]['finish_reason'], 'stop')
        self.assertEqual([t.role for t in p.requests[-1].turns], ['user', 'user'])
        self.assertEqual(p.requests[-1].turns[0].content, 'Escribe un cuento sin animales.')
