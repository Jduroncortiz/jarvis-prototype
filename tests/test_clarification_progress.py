import copy
import json
import time
import unicodedata
import unittest
from unittest.mock import Mock

from jarvis.auth import AuthStore
from jarvis.core.adaptive import DecisionError, Resolver, strict_json
from jarvis.core.clarifications import ACTIVE_SECONDS, LIMITS, Progress, TaskLimit, question
from jarvis.core.sessions import Sessions
from jarvis.core.task import current, task
from jarvis.models.base import ModelDelta
from jarvis.state import StateStore
from test_adaptive_core import Decisions
from test_current_turn import chat, decision
import test_current_turn as fixtures


def clarify(field='servings', text='¿Para cuántas personas quieres la receta?', **extra):
    value = decision('clarify', goal='conversation', arguments={'field': field, 'question': text}, **extra)
    value.pop('relation')
    value.pop('need')
    return value


class ClarificationProgressTest(unittest.TestCase):
    def cycle(self, proposal, previous=None, message='dos', turn=1):
        if previous:
            proposal = {'relation': 'continue', **proposal}
        provider = Decisions([proposal])
        tools = Mock()
        resolver = Resolver(provider, tools, Mock(), lambda: None, Mock(),
                            {'steps': 3, 'queries': 3, 'inferences': 3}, 'synthetic', time.monotonic()+5)
        states = list(resolver.run(message, {'task': previous, 'turn': turn, 'message_id': turn}))
        return resolver, provider, tools, states

    def test_paraphrased_datum_stops_without_forcing_generation(self):
        first, _, _, _ = self.cycle(clarify(), message='Propón una receta sencilla.')
        again, p, tools, states = self.cycle(clarify(text='¿Cuántos comensales habrá?'), first.task)
        self.assertEqual(states[-1]['resolution']['task_status'], 'no_progress')
        self.assertEqual(again.task['id'], first.task['id'])
        self.assertEqual(again.task['expires'], first.task['expires'])
        self.assertEqual(again.task['pending'], first.task['pending'])
        self.assertEqual(again.progress.value['received'][0]['message_id'], 1)
        self.assertEqual(len(p.requests), 1)
        tools.assert_not_called()
        self.assertIsNone(again.outcome)
        third, p, tools, _ = self.cycle(clarify(), again.task)
        self.assertEqual(len(p.requests), 0)
        tools.assert_not_called()
        self.assertEqual(third.task['progress']['counts']['inferences'], 2)

    def test_same_question_cannot_escape_by_renaming_field(self):
        first, _, _, _ = self.cycle(clarify(), message='Receta sencilla.')
        second, _, _, states = self.cycle(clarify('guest_count'), first.task)
        self.assertEqual(states[-1]['resolution']['reason'], 'clarification_repeated')
        self.assertEqual(second.task['progress']['counts']['clarifications'], 1)

    def test_two_genuinely_different_data_allowed_then_answer(self):
        first, _, _, _ = self.cycle(clarify(), message='Propón una receta.')
        second, _, _, states = self.cycle(clarify('diet', '¿Hay alguna restricción alimentaria?'), first.task)
        self.assertEqual(states[-1]['resolution']['task_status'], 'needs_clarification')
        self.assertEqual(first.task['id'], second.task['id'])
        final, _, tools, _ = self.cycle(decision(), second.task, 'Vegetariana', 3)
        self.assertEqual(final.outcome, 'answer')
        self.assertIsNone(final.reply)
        tools.assert_not_called()
        self.assertEqual(final.task['progress']['counts']['clarifications'], 2)

    def test_new_topic_resets_identity_and_charges_its_classification(self):
        first, _, _, _ = self.cycle(clarify(), message='Propón una receta.')
        next_task, _, _, _ = self.cycle(decision(relation='replace'), first.task, 'Escribe un poema sobre el mar.')
        self.assertNotEqual(first.task['id'], next_task.task['id'])
        self.assertIsNone(next_task.task['pending'])
        self.assertEqual(next_task.task['progress']['asked'], [])
        self.assertEqual(next_task.task['progress']['counts']['inferences'], 1)
        self.assertEqual(next_task.composition['user_turns'][-1]['text'], 'Escribe un poema sobre el mar.')
        self.assertIsNone(current(first.task, 1, first.task['expires']+1))
        self.assertIsNone(current(first.task, 8))

    def test_cumulative_limits_not_refunded_by_reconstruction(self):
        progress = Progress()
        for field in ('servings', 'diet', 'time'):
            self.assertIsNone(progress.ask(field, f'¿Qué {field} necesitas?', 1)[0])
        self.assertEqual(progress.ask('equipment', '¿Qué utensilios tienes?', 2)[0], 'clarification_budget')
        saved = task('Receta', 'conversation', {})
        saved['progress'] = progress.document()
        saved['progress']['counts']['inferences'] = LIMITS['inferences']
        resolver, p, tools, states = self.cycle(decision(), saved)
        self.assertEqual(len(p.requests), 0)
        self.assertEqual(states[-1]['resolution']['task_status'], 'no_progress')
        tools.assert_not_called()
        saved['progress']['counts']['inferences'] = 0
        saved['progress']['active_seconds'] = ACTIVE_SECONDS
        _, p, _, states = self.cycle(decision(), saved)
        self.assertEqual(len(p.requests), 0)
        self.assertEqual(states[-1]['resolution']['reason'], 'task_budget')

    def test_unclean_restart_keeps_inflight_time_reservation(self):
        p = Progress()
        p.reserve(('inferences',), 30)
        restored = Progress({'progress': p.document()})
        self.assertGreaterEqual(restored.base_seconds, 30)
        self.assertEqual(restored.value['counts']['inferences'], 1)
        p.complete()
        self.assertNotIn('inflight_seconds', p.document())

    def test_stopped_attempts_do_not_renew_expiry_or_refund_through_turn_age(self):
        first, _, _, _ = self.cycle(clarify(), message='Receta sencilla.')
        stopped, _, _, _ = self.cycle(clarify(), first.task, turn=2)
        expires = stopped.task['expires']
        for turn in range(3, 10):
            self.assertIsNotNone(current(stopped.task, turn))
            stopped, p, tools, _ = self.cycle(clarify(), stopped.task, turn=turn)
            self.assertEqual(p.requests, [])
            tools.assert_not_called()
            self.assertEqual(stopped.task['expires'], expires)
            self.assertEqual(stopped.task['progress']['counts']['inferences'], 2)

    def test_legacy_untyped_question_is_not_treated_as_a_new_datum(self):
        prior = task('Receta', 'conversation', {}, pending={'question': '¿Para cuántas personas?', 'choices': []})
        r, _, tools, states = self.cycle(clarify('diet', '¿Qué ingredientes prefieres?'), prior)
        self.assertEqual(states[-1]['resolution']['reason'], 'clarification_untracked')
        self.assertEqual(r.task['pending'], prior['pending'])
        tools.assert_not_called()

    def test_complete_character_boundary_and_nfc_not_ascii_substitution(self):
        complete = '¿'+('á'*238)+'?'
        self.assertEqual(len(question(complete)), 240)
        decomposed = unicodedata.normalize('NFD', '¿El año próximo o mañana?')
        self.assertEqual(question(decomposed), '¿El año próximo o mañana?')
        self.assertNotIn('ano', question(decomposed))
        for value in (complete+'?', '¿'+('a'*239), '¿Para la receta y?', '¿Para cuántas personas...?', '\ud800'):
            with self.subTest(value=repr(value)), self.assertRaises(ValueError):
                question(value)
        with self.assertRaises(DecisionError) as raised:
            strict_json('"\\ud800"')
        self.assertEqual(raised.exception.reason, 'unicode_invalid')

    def test_incomplete_question_is_technical_error_not_model_refusal(self):
        r, p, tools, states = self.cycle(clarify(text='¿'+('a'*239)))
        self.assertEqual(states[-1]['resolution']['task_status'], 'error')
        self.assertEqual(states[-1]['resolution']['origin'], 'coordinator')
        self.assertEqual(states[-1]['resolution']['reason'], 'clarification_incomplete')
        self.assertEqual(r.budget.usage[0]['truncated'], False)
        self.assertNotEqual(r.outcome, 'answer')
        tools.assert_not_called()
        self.assertEqual(len(p.requests), 1)


class ClarificationApiTest(unittest.TestCase):
    setUp = fixtures.CurrentTurnApiTest.setUp
    stop = fixtures.CurrentTurnApiTest.stop
    call = fixtures.CurrentTurnApiTest.call
    conversation = fixtures.CurrentTurnApiTest.conversation
    enable = fixtures.CurrentTurnApiTest.enable
    run_turn = fixtures.CurrentTurnApiTest.run_turn

    def saved(self, cid, actor='alice'):
        return self.server.sessions.owned(self.users[actor]).get(cid)['task_context']

    def test_recipe_reload_duplicate_retry_and_owner_isolation(self):
        self.enable()
        p = self.server.sessions.provider = Decisions([clarify()])
        p.stream = Mock(side_effect=AssertionError('No forced generation'))
        self.server.sessions.tools = Mock()
        cid = self.conversation(self.alice)
        first = self.run_turn(cid, 'Propón una receta sencilla.')
        self.assertEqual(first[-1]['task_status'], 'needs_clarification')
        original = copy.deepcopy(self.saved(cid))
        store = StateStore(self.directory.name)
        p = Decisions([{'relation': 'continue', **clarify(text='¿Cuántos comensales habrá?')}])
        self.server.sessions = Sessions(store, p, Mock(), AuthStore(store))
        events = self.run_turn(cid, 'dos')
        self.assertEqual(events[-1]['task_status'], 'no_progress')
        self.assertEqual(self.saved(cid)['id'], original['id'])
        self.assertEqual(self.saved(cid)['progress']['counts']['inferences'], 2)
        p = self.server.sessions.provider = Decisions([])
        self.run_turn(cid, 'dos')
        self.assertEqual(p.requests, [])
        self.assertEqual(self.call('/api/conversations/'+cid+'/reset-task', {}, self.bob)[0], 404)
        self.assertEqual(self.call('/api/conversations/'+cid+'/reset-task', {}, self.admin)[0], 404)
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0], 404)
        other = self.conversation(self.alice)
        self.assertIsNone(self.saved(other))
        self.assertEqual(self.call('/api/conversations/'+cid+'/reset-task', {}, self.alice)[0], 200)
        self.assertIsNone(self.saved(cid))
        self.assertEqual(len(self.call('/api/conversations/'+cid, actor=self.alice)[1]['messages']), 6)
        self.server.sessions.tools.execute.assert_not_called()

    def test_reset_requires_csrf_and_idle_and_does_not_change_history(self):
        self.enable()
        cid = self.conversation(self.alice)
        path = '/api/conversations/'+cid+'/reset-task'
        self.assertEqual(self.call(path, {}, self.alice, {'X-CSRF-Token': 'bad'})[0], 403)
        self.assertEqual(self.call(path, {}, self.alice, {'Origin': 'http://evil.example'})[0], 403)
        self.server.sessions.slot.acquire()
        try:
            self.assertEqual(self.call(path, {}, self.alice)[0], 429)
        finally:
            self.server.sessions.slot.release()
        self.assertEqual(self.call(path, {'task_id': 'arbitrary'}, self.alice)[0], 400)

    def test_expired_pending_starts_new_scope_and_replay_retains_status(self):
        from uuid import uuid4
        self.enable()
        cid = self.conversation(self.alice)
        self.server.sessions.provider = Decisions([clarify()])
        key = str(uuid4())
        path = '/api/conversations/'+cid+'/stream'
        body = {'message': 'Propón una receta.', 'submission_id': key}
        first = self.call(path, body, self.alice)[1]
        before = self.saved(cid)
        replay = self.call(path, body, self.alice)[1]
        self.assertEqual(replay[-1]['task_status'], first[-1]['task_status'])
        self.assertTrue(replay[-1]['replayed'])
        before['expires'] = time.time()-1
        self.server.sessions.owned(self.users['alice']).task_context(cid, before)
        self.server.sessions.provider = Decisions([clarify()])
        self.run_turn(cid, 'Necesito otra receta.')
        self.assertNotEqual(self.saved(cid)['id'], before['id'])
        self.assertEqual(self.saved(cid)['progress']['counts']['inferences'], 1)

    def test_exhausted_active_time_is_no_progress_not_timeout_or_model_refusal(self):
        self.enable()
        cid = self.conversation(self.alice)
        self.server.sessions.provider = Decisions([clarify()])
        self.run_turn(cid, 'Propón una receta.')
        saved = self.saved(cid)
        saved['progress']['active_seconds'] = ACTIVE_SECONDS
        self.server.sessions.owned(self.users['alice']).task_context(cid, saved)
        p = self.server.sessions.provider = Decisions([])
        events = self.run_turn(cid, 'dos')
        self.assertEqual(events[-1]['task_status'], 'no_progress')
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(p.requests, [])
        self.assertIn('presupuesto', ''.join(e['text'] for e in events if e['type'] == 'delta'))

    def test_unicode_question_survives_sse_sqlite_and_reload(self):
        self.enable()
        value = '¿El año próximo, mañana o después?'
        p = self.server.sessions.provider = Decisions([clarify('date', unicodedata.normalize('NFD', value))])
        cid = self.conversation(self.alice)
        events = self.run_turn(cid, 'Necesito una fecha.')
        self.assertEqual(''.join(e['text'] for e in events if e['type'] == 'delta'), value)
        row = self.call('/api/conversations/'+cid, actor=self.alice)[1]['messages'][-1]
        self.assertEqual(row['content'], value)
        self.assertEqual(self.saved(cid)['pending']['question'], value)
        self.assertEqual(len(p.requests), 1)

    def test_cancel_retains_task_identity_and_spent_inferences(self):
        self.enable()
        cid = self.conversation(self.alice)
        self.server.sessions.provider = Decisions([clarify()])
        self.run_turn(cid, 'Propón una receta.')
        original = copy.deepcopy(self.saved(cid))
        p = self.server.sessions.provider = Decisions([decision()])
        p.cancel = Mock()
        def stream(request):
            self.server.sessions.cancel(request.request_id, self.users['alice'])
            yield ModelDelta('No debe llegar al navegador')
        p.stream = Mock(side_effect=stream)
        events = self.run_turn(cid, 'dos')
        self.assertEqual(events[-1]['task_status'], 'cancelled')
        saved = self.saved(cid)
        self.assertEqual(saved['id'], original['id'])
        self.assertEqual(saved['progress']['counts']['inferences'], 3)
        self.assertNotIn('inflight_seconds', saved['progress'])
        self.assertFalse(self.server.sessions.slot.locked())

    def test_benign_conversation_humor_and_fiction_preserve_provider_text(self):
        self.enable()
        for message in ('Hablemos de nuestras aficiones.', 'Cuéntame un chiste sobre un reloj.', 'Inventa un cuento sobre una biblioteca.'):
            with self.subTest(message=message):
                p = self.server.sessions.provider = Decisions([decision()])
                chat(p, 'Texto del proveedor: el año próximo. ¡Sin cambios!')
                tools = self.server.sessions.tools = Mock()
                events = self.run_turn(self.conversation(self.alice), message)
                self.assertTrue(''.join(e['text'] for e in events if e['type'] == 'delta').endswith('Texto del proveedor: el año próximo. ¡Sin cambios!'))
                self.assertEqual(events[-1]['task_status'], 'resolved')
                tools.execute.assert_not_called()

