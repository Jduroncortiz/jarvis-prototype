"""Clock-controlled content limits, not measurements of GGUF performance."""
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from jarvis.core.response_generation import content_stream, output_target
from jarvis.models.base import ModelDelta, ModelRequest, ProviderCapabilities, Turn
from jarvis.models.errors import ModelTimeout
from jarvis.state import DEFAULTS, validate_options
from jarvis.auth import AuthStore
import test_conversation_completion as fixtures
from test_task_deadlines import Clock


class GenerationTest(unittest.TestCase):
    def run_stream(self, replies, automatic=True, limit=768, available=2048):
        self.requests, self.attempts = [], []
        self.provider = Mock(capabilities=ProviderCapabilities(available, 1536, True))
        self.provider.count_tokens.return_value = 100
        def stream(request):
            self.requests.append(request)
            value = replies.pop(0)
            yield ModelDelta(value[0])
            if isinstance(value[1], Exception):
                raise value[1]
            yield ModelDelta(finish_reason=value[1], prompt_tokens=100, completion_tokens=value[2])
        self.provider.stream.side_effect = stream
        request = ModelRequest('synthetic', 'Escribe sin animales.', (Turn('user', 'Escribe sin animales.'),), limit)
        return list(content_stream(self.provider, request, automatic=automatic, deadline=1120,
            check=lambda: None, reserve=0, attempts=self.attempts, take_continuation=lambda: True))

    def test_normal_eos_and_manual_length_do_not_continue(self):
        for automatic, reason in ((True, 'stop'), (False, 'length')):
            events = self.run_stream([('Texto.', reason, 192)], automatic, 192)
            self.assertEqual(len(self.requests), 1)
            self.assertEqual(events[-1]['finish_reason'], reason)
            self.assertEqual(self.requests[0].max_tokens, 192)

    def test_length_continues_same_turn_with_constraints_and_overlap_removed(self):
        events = self.run_stream([('El mar respira', 'length', 512), ('respira despacio.', 'stop', 12)])
        self.assertEqual(''.join(e['text'] for e in events if e['type']=='delta'), 'El mar respira despacio.')
        self.assertEqual(self.requests[1].turns[0].content, 'Escribe sin animales.')
        self.assertEqual(self.requests[1].max_tokens, 256)
        self.assertEqual(events[-1]['usage'], {'prompt_tokens':200, 'completion_tokens':524})

    def test_repetition_and_aggregate_budget_are_terminal_length(self):
        events = self.run_stream([('Texto parcial', 'length', 512), ('Texto parcial', 'stop', 10)])
        self.assertEqual(events[-1]['continuation_stop'], 'no_progress')
        self.assertEqual(events[-1]['finish_reason'], 'length')
        self.assertEqual(''.join(e['text'] for e in events if e['type']=='delta'), 'Texto parcial')
        events = self.run_stream([('A', 'length', 512), ('B', 'length', 256)])
        self.assertEqual(events[-1]['continuation_stop'], 'aggregate_tokens')
        self.assertEqual(len(self.requests), 2)

    def test_max_continuations_context_and_unknown_usage_are_bounded(self):
        events = self.run_stream([('A', 'length', 1), ('B', 'length', 1), ('C', 'length', 1)], limit=1536)
        self.assertEqual(events[-1]['continuation_stop'], 'continuation_limit')
        events = self.run_stream([('A', 'length', None)])
        self.assertEqual(events[-1]['continuation_stop'], 'usage_unknown')
        self.assertIsNone(events[-1]['usage']['completion_tokens'])
        events = self.run_stream([('A', 'length', 1)], available=100)
        self.assertEqual(events[-1]['continuation_stop'], 'context_limit')

    def test_timeout_and_cancellation_never_continue(self):
        for error in (ModelTimeout('synthetic timeout'), InterruptedError('cancelled')):
            with self.assertRaises(type(error)):
                self.run_stream([('Parcial', error, None)])
            self.assertEqual(len(self.requests), 1)
            self.assertIsNone(self.attempts[-1]['completion_tokens'])

    def test_structural_extent_not_a_planner_inference(self):
        capabilities = ProviderCapabilities(2048, 1536, True)
        for request, expected in (('Un poema breve',256), ('Explica con detalle',768),
                                  ('Texto de 600 palabras',1200), ('Desarrolla una comparación',1536)):
            self.assertEqual(output_target(request, DEFAULTS, capabilities), expected)
        self.assertEqual(output_target('Texto largo', {**DEFAULTS, 'length_mode':'manual','manual_tokens':192}, capabilities), 192)


class SessionGenerationTest(unittest.TestCase):
    setUp = fixtures.ConversationCompletionTest.setUp
    turn = fixtures.ConversationCompletionTest.turn

    def scripted(self, clock, replies):
        requests = []
        def stream(request):
            requests.append(request)
            text, reason, elapsed, tokens = replies.pop(0)
            clock.advance(elapsed)
            yield ModelDelta(text)
            if isinstance(reason, Exception):
                raise reason
            yield ModelDelta(finish_reason=reason,prompt_tokens=100,completion_tokens=tokens)
        self.provider.stream = Mock(side_effect=stream)
        return requests

    def test_extended_precedence_old_defaults_and_admin_ceiling_survive_reload(self):
        self.assertEqual(self.auth.effective(self.owner)['request_timeout'], 120)
        self.auth.update_preferences(self.owner, {'deadline_mode':'extended','extended_timeout':280})
        self.auth.update_limits({'extended_timeout':240})
        self.assertEqual(self.auth.effective(self.owner)['request_timeout'], 240)
        self.repo.update_options(self.cid, {'deadline_mode':'standard','timeout':90})
        reloaded = AuthStore(self.store)
        self.assertEqual(reloaded.effective(self.owner,self.repo.get(self.cid)['options'])['request_timeout'], 90)
        for value in (0,301,True):
            with self.assertRaises(ValueError):
                validate_options({'extended_timeout':value})

    def test_same_absolute_deadline_continuation_and_idempotency(self):
        clock = Clock()
        self.auth.update_preferences(self.owner, {'deadline_mode':'extended','extended_timeout':300})
        self.store.update_resolution({'enabled':False})
        requests = self.scripted(clock,[('Primera parte', 'length', 40, 512), (' final.', 'stop', 30, 10)])
        key = str(uuid4())
        with patch('time.monotonic',clock.now):
            events = self.turn('Escribe un texto.', submission_id=key)
            replay = self.turn('Escribe un texto.', submission_id=key)
        self.assertEqual([r.timeout for r in requests], [300,260])
        self.assertEqual(events[-1]['finish_reason'],'stop')
        self.assertTrue(replay[-1]['replayed'])
        self.assertEqual(len(self.repo.get(self.cid)['messages']),2)
        report=self.repo.get(self.cid)['web_runs'][-1]['evidence']['generation']
        self.assertEqual([a['seconds'] for a in report['attempts']],[40,30])

    def test_continuation_timeout_preserves_partial_and_reload_button(self):
        clock = Clock()
        self.store.update_resolution({'enabled':False})
        requests = self.scripted(clock,[('Texto', 'length', 100, 512), (' parcial', ModelTimeout('corte'), 10, None)])
        with patch('time.monotonic',clock.now):
            events=self.turn('Escribe un texto.')
        self.assertEqual(events[-1]['finish_reason'],'timeout')
        self.assertEqual([r.timeout for r in requests],[120,20])
        saved=self.repo.get(self.cid)['messages'][-1]
        self.assertEqual(saved['content'],'Texto parcial')
        self.assertTrue(saved['continuable'])
        self.assertIsNone(self.repo.get(self.cid)['web_runs'][-1]['evidence']['generation']['usage']['completion_tokens'])
