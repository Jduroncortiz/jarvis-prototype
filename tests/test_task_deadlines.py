import copy
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from jarvis.auth import AuthStore
from jarvis.core.adaptive import Resolver
from jarvis.core.clarifications import Progress
from jarvis.core.sessions import Sessions
from jarvis.core.task import task
from jarvis.models.base import ModelDelta
from jarvis.models.errors import ModelTimeout
from jarvis.state import StateStore
from auth_helpers import PASSWORD
from test_adaptive_core import Decisions
from test_current_turn import decision


class Clock:
    def __init__(self):
        self.value = 1000.0

    def now(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def previous():
    saved = task('Propón una receta sencilla.', 'conversation', {})
    saved['progress'] = Progress().document()
    saved['progress']['active_seconds'] = 237
    saved['progress']['counts']['inferences'] = 2
    return saved


class SlowDecisions(Decisions):
    def __init__(self, clock, relation, delay):
        super().__init__([decision(relation=relation)])
        self.clock, self.delay = clock, delay
        self.token_delay = 0

    def count_tokens(self, *args, **kwargs):
        self.clock.advance(self.token_delay)
        self.token_delay = 0
        return super().count_tokens(*args, **kwargs)

    def generate(self, request):
        self.clock.advance(self.delay)
        return super().generate(request)


class ResolverDeadlineTest(unittest.TestCase):
    def run_case(self, relation='replace', delay=0):
        self.clock = Clock()
        with patch('time.monotonic', self.clock.now):
            saved = previous()
            provider = SlowDecisions(self.clock, relation, delay)
            resolver = Resolver(provider, Mock(), Mock(), lambda: None, Mock(),
                                {'steps': 3, 'queries': 3, 'inferences': 3}, 'synthetic', 1120)
            states = list(resolver.run('Ahora escribe un poema breve sobre el mar', {'task': saved}))
        return saved, provider, resolver, states

    def test_replace_with_237_seconds_uses_current_request_ceiling(self):
        saved, _, resolver, _ = self.run_case()
        self.assertNotEqual(saved['id'], resolver.task['id'])
        self.assertEqual(resolver.progress.base_seconds, 0)
        self.assertEqual(resolver.budget.deadline, 1120)
        self.assertEqual(resolver.outcome, 'answer')

    def test_slow_valid_replacement_does_not_inherit_old_three_seconds(self):
        saved, provider, resolver, _ = self.run_case(delay=5)
        self.assertEqual(provider.requests[0].timeout, 120)
        self.assertNotEqual(saved['id'], resolver.task['id'])
        self.assertEqual(resolver.budget.deadline, 1120)
        self.assertEqual(resolver.task['progress']['active_seconds'], 5)
        self.assertEqual(resolver.outcome, 'answer')

    def test_continue_keeps_consumption_and_original_identity(self):
        saved, _, resolver, _ = self.run_case('continue', 1)
        self.assertEqual(saved['id'], resolver.task['id'])
        self.assertEqual(resolver.budget.deadline, 1003)
        self.assertEqual(resolver.task['progress']['active_seconds'], 238)
        self.assertEqual(resolver.task['progress']['counts']['inferences'], 3)

    def test_slow_continuation_cannot_generate_after_old_budget_is_spent(self):
        saved, _, resolver, states = self.run_case('continue', 5)
        self.assertEqual(saved['id'], resolver.task['id'])
        self.assertIsNone(resolver.outcome)
        self.assertEqual(states[-1]['resolution']['task_status'], 'no_progress')
        self.assertEqual(states[-1]['resolution']['reason'], 'task_budget')

    def test_late_replacement_cannot_extend_original_request_deadline(self):
        with self.assertRaises(ModelTimeout):
            self.run_case(delay=121)


class SessionDeadlineTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = StateStore(self.directory.name)
        self.auth = AuthStore(self.store)
        self.auth.bootstrap('synthetic-admin', PASSWORD)
        self.owner = self.auth.users()[0]['id']
        self.auth.update_preferences(self.owner, {'web_mode': 'automatic', 'timeout': 120})
        self.store.update_resolution({'enabled': True})
        self.clock = Clock()
        self.timing = patch('time.monotonic', self.clock.now)
        self.timing.start()
        self.addCleanup(self.timing.stop)
        self.sessions = Sessions(self.store, Decisions([]), Mock(), self.auth)
        self.cid = self.sessions.owned(self.owner).create()['id']
        self.old = previous()
        self.sessions.owned(self.owner).task_context(self.cid, self.old)
        self.generations = []

    def provider(self, relation='replace', context_delay=0, generation_delay=0, cancel=False):
        provider = SlowDecisions(self.clock, relation, context_delay)
        provider.cancel = Mock()
        def stream(request):
            self.generations.append(request)
            self.clock.advance(generation_delay)
            if cancel:
                self.sessions.cancel(request.request_id, self.owner)
            yield ModelDelta('Un poema breve sobre el mar.')
            yield ModelDelta(finish_reason='stop', prompt_tokens=100, completion_tokens=10)
        provider.stream = Mock(side_effect=stream)
        self.sessions.provider = provider
        return provider

    def turn(self, message='Ahora escribe un poema breve sobre el mar'):
        return list(self.sessions.stream(self.cid, message, owner=self.owner))

    def saved(self):
        return self.sessions.owned(self.owner).get(self.cid)['task_context']

    def test_replace_propagates_recomputed_deadline_to_generation(self):
        self.provider(context_delay=.5, generation_delay=5)
        events = self.turn()
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(self.generations[0].timeout, 119.5)
        evidence = self.sessions.owned(self.owner).get(self.cid)['web_runs'][-1]['evidence']
        entry = next(e for e in evidence['resolution']['trace'] if e['kind'] == 'generation_budget')
        self.assertEqual(entry['timeout_seconds'], self.generations[0].timeout)
        self.assertNotEqual(self.saved()['id'], self.old['id'])
        self.assertEqual(self.saved()['progress']['active_seconds'], 5.5)

    def test_slow_provider_and_reload_keep_only_new_task_consumption(self):
        self.provider(context_delay=5, generation_delay=2)
        self.assertEqual(self.turn()[-1]['finish_reason'], 'stop')
        self.assertEqual(self.generations[-1].timeout, 115)
        saved = copy.deepcopy(self.saved())
        self.assertEqual(saved['progress']['active_seconds'], 7)
        self.assertEqual(saved['progress']['counts']['inferences'], 2)
        # Exercise a genuinely pending adaptive workflow on reload. Ordinary
        # completed writing now uses native history with a per-request budget.
        saved['pending'] = {'field':'detail','question':'¿Qué detalle quieres cambiar?','choices':[]}
        self.sessions.owned(self.owner).task_context(self.cid, saved)
        self.sessions = Sessions(StateStore(self.directory.name), Decisions([]), Mock(), AuthStore(self.store))
        self.assertEqual(self.saved(), saved)
        self.provider('continue', context_delay=1, generation_delay=1)
        self.assertEqual(self.turn('Hazlo más breve.')[-1]['finish_reason'], 'stop')
        self.assertEqual(self.generations[-1].timeout, 119)
        self.assertEqual(self.saved()['id'], saved['id'])
        self.assertEqual(self.saved()['progress']['active_seconds'], 9)
        self.assertEqual(self.saved()['progress']['counts']['inferences'], 4)

    def test_continue_generation_receives_only_old_remaining_time(self):
        self.provider('continue', context_delay=1, generation_delay=1)
        self.assertEqual(self.turn('Hazla más sencilla.')[-1]['finish_reason'], 'stop')
        self.assertEqual(self.generations[0].timeout, 2)
        self.assertEqual(self.saved()['id'], self.old['id'])
        self.assertEqual(self.saved()['progress']['active_seconds'], 239)

    def test_slow_tokenizer_is_inside_current_request_not_previous_task(self):
        provider = self.provider(context_delay=1, generation_delay=2)
        provider.token_delay = 4
        self.assertEqual(self.turn()[-1]['finish_reason'], 'stop')
        self.assertEqual(provider.requests[0].timeout, 116)
        self.assertEqual(self.generations[0].timeout, 115)
        self.assertEqual(self.saved()['progress']['active_seconds'], 7)

    def test_routing_reservation_covers_current_request_for_unclean_reload(self):
        provider = self.provider(context_delay=1)
        def crash(request):
            saved = self.saved()
            self.assertEqual(saved['progress']['inflight_seconds'], 120)
            self.assertEqual(Progress(saved).base_seconds, 357)
            raise InterruptedError('controlled interruption during routing')
        provider.generate = Mock(side_effect=crash)
        self.assertEqual(self.turn()[-1]['finish_reason'], 'error')
        self.assertEqual(self.saved()['id'], self.old['id'])
        self.assertEqual(self.saved()['progress']['counts']['inferences'], 3)

    def test_slow_continuation_does_not_start_generation(self):
        provider = self.provider('continue', context_delay=5)
        events = self.turn('Hazla más sencilla.')
        self.assertEqual(events[-1]['task_status'], 'no_progress')
        self.assertEqual(self.generations, [])
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(self.saved()['id'], self.old['id'])
        self.assertEqual(self.saved()['progress']['active_seconds'], 242)

    def test_replace_never_renews_current_request_timeout(self):
        self.provider(context_delay=119, generation_delay=2)
        events = self.turn()
        self.assertEqual(self.generations[0].timeout, 1)
        self.assertEqual(events[-1]['finish_reason'], 'timeout')
        self.assertNotEqual(self.saved()['id'], self.old['id'])
        self.assertEqual(self.saved()['progress']['active_seconds'], 121)

    def test_cancel_replacement_then_reload_retains_new_identity_and_cost(self):
        self.provider(context_delay=5, generation_delay=2, cancel=True)
        self.assertEqual(self.turn()[-1]['finish_reason'], 'cancelled')
        saved = copy.deepcopy(self.saved())
        self.assertNotEqual(saved['id'], self.old['id'])
        self.assertEqual(saved['progress']['active_seconds'], 7)
        self.assertEqual(saved['progress']['counts']['inferences'], 2)
        self.assertEqual(saved['progress']['status'], 'cancelled')
        self.sessions = Sessions(StateStore(self.directory.name), Decisions([]), Mock(), AuthStore(self.store))
        self.assertEqual(self.saved(), saved)
        self.assertFalse(self.sessions.slot.locked())

    def test_explicit_new_task_has_full_current_request_budget(self):
        self.sessions.reset_task(self.cid, self.owner)
        provider = Decisions([{'goal': 'conversation', 'tool': 'answer', 'arguments': {}}])
        def stream(request):
            self.generations.append(request)
            yield ModelDelta('Un poema.')
            yield ModelDelta(finish_reason='stop')
        provider.stream = Mock(side_effect=stream)
        self.sessions.provider = provider
        self.assertEqual(self.turn()[-1]['finish_reason'], 'stop')
        self.assertEqual(self.generations[0].timeout, 120)
        self.assertNotEqual(self.saved()['id'], self.old['id'])
