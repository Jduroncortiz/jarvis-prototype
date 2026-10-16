import copy
from datetime import datetime, timedelta, timezone
import json
import time
import unittest
from unittest.mock import Mock

import test_current_turn as fixtures
from test_adaptive_core import Decisions
from test_current_turn import decision, chat
from test_task_continuity import forecast
from jarvis.core.adaptive import Resolver
from jarvis.core.generation_context import generation_rows, forecast_frame
from jarvis.core.task import task


class RecoveryRowsTest(unittest.TestCase):
    def test_obsolete_assistant_is_annotated_not_an_unanswered_user_request(self):
        evidence = forecast({'location': 'Leuven, BE', 'day_offset': 1})
        evidence['sources'][0]['fetched_at'] = (datetime.now(timezone.utc)-timedelta(seconds=601)).isoformat()
        messages = [{'id': 1, 'role': 'user', 'content': 'Previsión mañana'},
                    {'id': 2, 'role': 'assistant', 'content': 'Mínima 7 °C, máxima 14 °C.', 'request_id': 'old', 'status': 'complete', 'finish_reason': 'stop'},
                    {'id': 3, 'role': 'user', 'content': 'Gracias.'}]
        original = copy.deepcopy(messages)
        rows, protected, _ = generation_rows({'messages': messages, 'web_runs': [{'request_id': 'old', 'evidence': evidence}]},
                                             {'user_turns': [{'message_id': i} for i in (1, 3)]}, 'r')
        self.assertEqual([r['role'] for r in rows], ['user', 'assistant', 'user'])
        self.assertIn('Metadato del coordinador', rows[1]['content'])
        self.assertNotIn('°C', rows[1]['content'])
        self.assertEqual(protected, {1, 2, 3})
        self.assertEqual(messages, original)  # Stored history is never rewritten.

    def test_failed_reply_marker_does_not_claim_success(self):
        messages = [{'id': 1, 'role': 'user', 'content': 'Petición'},
                    {'id': 2, 'role': 'assistant', 'content': 'Error privado', 'status': 'error', 'finish_reason': 'error'},
                    {'id': 3, 'role': 'user', 'content': 'De nuevo'}]
        rows, _, _ = generation_rows({'messages': messages}, {'user_turns': [{'message_id': i} for i in (1, 3)]}, 'r')
        self.assertEqual(rows[1]['role'], 'assistant')
        self.assertIn('error', rows[1]['content'])
        self.assertNotIn('Error privado', rows[1]['content'])

    def test_frame_uses_validated_local_target_not_utc_calendar_inference(self):
        data = forecast({'location': 'Leuven, BE', 'day_offset': 2})
        data['data'].update(date='2026-10-18', timezone='Europe/Brussels')
        data['sources'][0]['fetched_at'] = '2026-10-15T22:01:00+00:00'
        frame = forecast_frame(data)
        self.assertEqual(frame['requested_local_date'], '2026-10-18')
        self.assertEqual(frame['reference_local_date'], '2026-10-16')
        self.assertEqual(frame['temporal_arguments'], {'day_offset': 2})

    def test_absolute_date_is_not_mislabeled_as_reference_today(self):
        data = forecast({'location': 'Leuven, BE', 'day_offset': 0, 'date': '2026-10-20'})
        frame = forecast_frame(data)
        self.assertEqual(frame['requested_local_date'], '2026-10-20')
        self.assertNotIn('reference_local_date', frame)

    def test_weekday_zero_is_not_a_relative_day_offset(self):
        data = forecast({'location': 'Leuven, BE', 'day_offset': 0, 'weekday': 0})
        self.assertNotIn('reference_local_date', forecast_frame(data))

    def test_valid_wrong_search_cannot_replace_known_forecast_need(self):
        previous = task('Previsión mañana en Leuven, BE.', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        previous['evidence'] = forecast(previous['resolved_arguments'])
        provider = Decisions([decision(tool='search', goal='general', request_kind='retrieve',
                                       arguments={'query': 'tiempo Leuven', 'url': None})])
        execute = Mock(side_effect=lambda a, _: forecast(a['arguments']))
        resolver = Resolver(provider, execute, Mock(), lambda: None, Mock(),
                            {'steps': 3, 'queries': 3, 'inferences': 3}, 'r', time.monotonic()+5)
        list(resolver.run('Quería decir hoy en Leuven, BE.', {'task': previous}))
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(execute.call_args.args[0]['tool'], 'weather')
        self.assertEqual(execute.call_args.args[0]['arguments']['day_offset'], 0)

    def test_prohibited_read_is_not_recovered_by_switching_tool(self):
        previous = task('Previsión mañana', 'weather', {'location': 'Leuven, BE', 'day_offset': 1})
        for url, reason in (('http://127.0.0.1/private', 'schema_invalid'),
                            ('https://example.net/private', 'unauthorized_destination')):
            with self.subTest(url=url):
                provider = Decisions([decision(tool='read', goal='read', request_kind='retrieve', arguments={'query': 'lee', 'url': url})])
                execute = Mock()
                resolver = Resolver(provider, execute, Mock(), lambda: None, Mock(),
                                    {'steps': 3, 'queries': 3, 'inferences': 3}, 'r', time.monotonic()+5)
                events = list(resolver.run('Quería decir hoy en Leuven, BE.', {'task': previous}))
                execute.assert_not_called()
                self.assertEqual(events[-1]['state'], 'failed')
                self.assertIn(reason, str(resolver.trace))


class RecoveryApiTest(unittest.TestCase):
    setUp = fixtures.CurrentTurnApiTest.setUp
    stop = fixtures.CurrentTurnApiTest.stop
    call = fixtures.CurrentTurnApiTest.call
    conversation = fixtures.CurrentTurnApiTest.conversation
    enable = fixtures.CurrentTurnApiTest.enable
    run_turn = fixtures.CurrentTurnApiTest.run_turn

    def test_expired_responded_history_keeps_role_positions_without_old_figures(self):
        from scripts.evaluate_current_turn import ControlledTools
        self.enable()
        self.server.sessions.tools = ControlledTools()
        cid = self.conversation(self.alice)
        self.run_turn(cid, '¿Qué tiempo hará mañana en Leuven, BE?')
        repository = self.server.sessions.owned(self.users['alice'])
        saved = repository.get(cid)
        context = saved['task_context']
        stamp = (datetime.now(timezone.utc)-timedelta(seconds=601)).isoformat()
        context['evidence']['sources'][0]['fetched_at'] = stamp
        repository.task_context(cid, context)
        evidence = saved['web_runs'][-1]['evidence']
        evidence['sources'][0]['fetched_at'] = stamp
        repository.evidence(cid, saved['web_runs'][-1]['request_id'], evidence)
        provider = self.server.sessions.provider = Decisions([decision(goal='conversation', delivery='compose')])
        chat(provider, 'De nada.')
        self.assertEqual(self.run_turn(cid, 'Gracias.')[-1]['finish_reason'], 'stop')
        turns = provider.requests[-1].turns
        self.assertEqual([t.role for t in turns], ['user', 'assistant', 'user'])
        self.assertIn('Metadato del coordinador', turns[1].content)
        self.assertNotIn('°C', turns[1].content)
        self.assertEqual(repository.get(cid)['messages'][1]['content'], saved['messages'][1]['content'])
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0], 404)
