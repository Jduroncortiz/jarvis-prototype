import unittest
from uuid import uuid4
from unittest.mock import Mock, patch

import test_adaptive_sessions as adaptive
from test_adaptive_core import Decisions
from test_task_continuity import forecast
from jarvis.core.sessions import Sessions
from jarvis.models.fake import FakeDeterministicProvider


class ContinuityApiTest(unittest.TestCase):
    setUp = adaptive.AdaptiveApiTest.setUp
    stop = adaptive.AdaptiveApiTest.stop
    call = adaptive.AdaptiveApiTest.call
    conversation = adaptive.AdaptiveApiTest.conversation
    enable = adaptive.AdaptiveApiTest.enable
    run_turn = adaptive.AdaptiveApiTest.run_turn
    def test_sequence_persists_private_task_across_reload(self):
        self.enable()
        def execute(action, *_):
            if action['arguments']['location'] == 'Lovaina':
                return {'state': 'clarification', 'reply': '¿En qué país está esa localidad?', 'choices': [{'name': 'Lovaina', 'country': 'Belgica'}]}
            return forecast(action['arguments'])
        tools = self.server.sessions.tools = Mock(execute=Mock(side_effect=execute))
        cid = self.conversation(self.alice)
        self.server.sessions.provider = Decisions([])
        self.run_turn(cid, 'Que tiempo hara manana en Bruselas?')
        for text, location in [('Y en Lovaina?', 'Lovaina'), ('Que tiempo hara en Lovaina?', 'Lovaina'),
                                ('Lovaina, Belgica.', 'Lovaina, Belgica'), ('Me refiero al tiempo.', 'Lovaina, Belgica')]:
            provider = Decisions([{'relation': 'continue', 'need': 'prevision manana en '+location,
                                  'goal': 'weather', 'tool': 'weather', 'arguments': {'location': location}}])
            provider.stream = FakeDeterministicProvider().stream
            self.server.sessions = Sessions(self.server.store, provider, tools=tools, auth=self.server.auth)
            events = self.run_turn(cid, text)
            self.assertEqual(events[-1]['finish_reason'], 'stop')
            saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
            self.assertEqual(saved['task_context']['constraints']['day_offset'], 1)
            self.assertEqual(saved['task_context']['entities']['location'], location)
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0], 404)
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.admin)[0], 404)
        other = self.conversation(self.bob)
        self.assertIsNone(self.call('/api/conversations/'+other, actor=self.bob)[1]['task_context'])

    def test_retries_same_key_do_not_repeat_tools_and_new_key_can_repeat_text(self):
        self.enable()
        tools = self.server.sessions.tools = Mock(execute=Mock(side_effect=lambda a, *_: forecast(a['arguments'])))
        cid = self.conversation(self.alice)
        key = str(uuid4())
        body = {'message': 'Que tiempo hara manana en Bruselas?', 'submission_id': key}
        path = '/api/conversations/'+cid+'/stream'
        first = self.call(path, body, self.alice)
        second = self.call(path, body, self.alice)
        self.assertEqual(first[1][0]['request_id'], second[1][0]['request_id'])
        self.assertTrue(second[1][-1]['replayed'])
        self.assertEqual(tools.execute.call_count, 1)
        self.assertEqual(len(self.call('/api/conversations/'+cid, actor=self.alice)[1]['messages']), 2)
        self.assertEqual(self.call(path, {**body, 'message': 'otro'}, self.alice)[0], 400)
        self.assertEqual(self.call(path, body, self.bob)[0], 404)
        self.call(path, {**body, 'submission_id': str(uuid4())}, self.alice)
        self.assertEqual(tools.execute.call_count, 2)
        self.assertEqual(len(self.call('/api/conversations/'+cid, actor=self.alice)[1]['messages']), 4)

    def test_wrong_classification_with_web_requested_recovers_weather(self):
        self.enable()
        args = {'location': 'Lovaina', 'day_offset': 0}
        self.server.sessions.provider = Decisions([{'goal': 'weather', 'tool': 'weather', 'arguments': args}])
        self.server.sessions.provider.stream = FakeDeterministicProvider().stream
        self.server.sessions.tools = Mock(execute=Mock(side_effect=[{'read': [], 'errors': ['captcha']}, forecast(args)]))
        cid = self.conversation(self.alice)
        # Inject the mistaken classification explicitly: granting web
        # permission no longer forces a search for every message.
        with patch('jarvis.core.sessions.search_plan', return_value={
                'tool': 'search', 'query': 'clima Lovaina', 'url': None}):
            status, events, _ = self.call('/api/conversations/'+cid+'/stream',
                                         {'message': 'Cuál es el clima de hoy en Lovaina?', 'web_requested': True}, self.alice)
        self.assertEqual(status, 200)
        self.assertEqual(self.server.sessions.tools.execute.call_count, 2)
        self.assertEqual([c.args[0]['tool'] for c in self.server.sessions.tools.execute.call_args_list], ['search', 'weather'])
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertIn('Lovaina', str(saved['web_runs'][-1]['evidence']['data']))

    def test_disconnect_before_ack_replays_cancelled_pair_without_generation(self):
        cid = self.conversation(self.alice)
        provider = self.server.sessions.provider = Mock(wraps=FakeDeterministicProvider())
        key = str(uuid4())
        stream = self.server.sessions.stream(cid, 'Hola', owner=self.users['alice'], submission_id=key)
        accepted = next(stream)
        stream.close()  # Equivalent to response socket disappearing before start is received.
        retry = list(self.server.sessions.stream(cid, 'Hola', owner=self.users['alice'], submission_id=key))
        self.assertEqual(accepted['request_id'], retry[0]['request_id'])
        self.assertEqual(retry[-1]['finish_reason'], 'cancelled')
        self.assertTrue(retry[-1]['replayed'])
        self.assertEqual(len(self.server.sessions.owned(self.users['alice']).get(cid)['messages']), 2)
        provider.stream.assert_not_called()
