from unittest.mock import Mock
import unittest
import test_adaptive_sessions as api
from test_adaptive_core import Decisions
from test_current_turn import chat


class ContextBudgetTest(unittest.TestCase):
    setUp = api.AdaptiveApiTest.setUp
    stop = api.AdaptiveApiTest.stop
    call = api.AdaptiveApiTest.call
    conversation = api.AdaptiveApiTest.conversation
    enable = api.AdaptiveApiTest.enable
    run_turn = api.AdaptiveApiTest.run_turn

    def test_context_too_large_for_protocol_uses_full_content_path_without_losing_negation(self):
        self.enable()
        provider = self.server.sessions.provider = Decisions([])
        provider.count_tokens = lambda turns, *_: 2000 if any('jarvis-resolution-v1' in t.content for t in turns) else 100
        provider.generate = Mock(side_effect=AssertionError('No inference fits in the protocol context'))
        chat(provider, 'Texto generado sin reemplazar las instrucciones del usuario.')
        cid = self.conversation(self.alice)
        messages = ['Escribe un cuento.', 'Sin animales, con final abierto.', 'Hazlo más breve.']
        for message in messages:
            self.assertEqual(self.run_turn(cid, message)[-1]['finish_reason'], 'stop')
        provider.generate.assert_not_called()
        request = provider.requests[-1]
        self.assertTrue(all(message in '\n'.join(t.content for t in request.turns) for message in messages))
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertEqual(saved['web_runs'][-1]['evidence']['resolution']['counts']['inferences'], 1)
        self.assertIn('planning_context', str(saved['web_runs'][0]['evidence']['resolution']))
        self.assertEqual(saved['web_runs'][-1]['evidence']['route']['kind'], 'conversation')

    def test_context_that_cannot_fit_content_fails_without_dropping_user_text(self):
        self.enable()
        provider = self.server.sessions.provider = Decisions([])
        provider.count_tokens = lambda *_: 5000
        provider.stream = Mock(side_effect=AssertionError('No content budget'))
        cid = self.conversation(self.alice)
        message = 'Conserva esta negación: sin animales.'
        self.assertEqual(self.run_turn(cid, message)[-1]['finish_reason'], 'error')
        provider.stream.assert_not_called()
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertEqual(saved['messages'][0]['content'], message)
        self.assertNotEqual(saved['messages'][-1]['status'], 'complete')
