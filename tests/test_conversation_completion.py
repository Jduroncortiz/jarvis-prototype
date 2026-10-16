"""Synthetic recipe/modification/topic change; no claim of GGUF quality."""
import tempfile
import json
import time
import unittest
from unittest.mock import Mock, patch

from jarvis.auth import AuthStore
from jarvis.core.clarifications import Progress
from jarvis.core.conversation_flow import authored_route, resumable
from jarvis.core.sessions import Sessions
from jarvis.core.task import task
from jarvis.models.base import ModelDelta, ModelResponse
from jarvis.models.errors import ModelTimeout, ModelUnavailable
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.state import StateStore
from auth_helpers import PASSWORD
from test_task_deadlines import Clock
import test_current_turn as api
from test_adaptive_core import Decisions


class ConversationRouteTest(unittest.TestCase):
    def test_authored_speech_acts_not_specific_subjects(self):
        for text in ('Propón una receta para dos personas.', 'Ahora escribe dos versos sobre el mar.',
                     'Redacta una carta de presentación.', 'Now write a short story.',
                     'Traduce este texto: mañana lloverá.'):
            self.assertIn(authored_route(text, {'messages':[{'role':'assistant','content':'Texto previo.'}]}),
                          ('authored_request','new_conversation_request'))

    def test_retrieval_and_pending_workflows_are_preserved(self):
        for text in ('Escribe un resumen de https://example.org', 'Escribe una crónica y consulta fuentes actuales.'):
            self.assertIsNone(authored_route(text, {}))
        prior = {'task_context': {'pending': {'field':'servings'}},
                 'messages':[{'role':'assistant','content':'¿Cuántos comensales?'}]}
        self.assertIsNone(authored_route('Propón una receta.', prior))
        self.assertEqual(authored_route('Ahora escribe un poema.', prior), 'new_conversation_request')
        self.assertIsNone(authored_route('Ahora escribe un poema.', {}, {'tool':'weather'}))
        self.assertIsNone(authored_route('Me interesa el próximo viaje espacial.', {}))

    def test_only_real_partial_content_can_resume(self):
        for reason in ('length', 'timeout'):
            self.assertTrue(resumable({'role':'assistant','finish_reason':reason,'content':'Texto parcial'}))
            self.assertFalse(resumable({'role':'assistant','finish_reason':reason,'content':'Respuesta del modelo (sin verificación externa):\n'}))
        self.assertFalse(resumable({'role':'assistant','finish_reason':'cancelled','content':'Texto'}))
        self.assertFalse(resumable({'role':'user','finish_reason':'timeout','content':'Texto'}))


class ConversationCompletionTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = StateStore(self.directory.name)
        self.auth = AuthStore(self.store)
        self.auth.bootstrap('synthetic-author', PASSWORD)
        self.owner = self.auth.users()[0]['id']
        self.auth.update_preferences(self.owner, {'web_mode':'automatic', 'timeout':120})
        self.store.update_resolution({'enabled':True})
        self.provider = FakeDeterministicProvider()
        self.provider.generate = Mock(return_value=ModelResponse('controlled',json.dumps(
            {'goal':'conversation','tool':'answer','arguments':{}}),100,40,'stop'))
        self.requests = []
        self.tools = Mock()
        self.sessions = Sessions(self.store, self.provider, self.tools, self.auth)
        self.repo = self.sessions.owned(self.owner)
        self.cid = self.repo.create()['id']

    def stream(self, text, reason='stop', delay=0, clock=None):
        def generate(request):
            self.requests.append(request)
            if clock:
                clock.advance(delay)
            if text:
                yield ModelDelta(text)
            if reason == 'timeout':
                raise ModelTimeout('Synthetic deadline')
            yield ModelDelta(finish_reason=reason,prompt_tokens=100,completion_tokens=40)
        self.provider.stream = Mock(side_effect=generate)

    def turn(self, message, **kwargs):
        return list(self.sessions.stream(self.cid, message, owner=self.owner, **kwargs))

    def test_four_turns_do_not_share_an_adaptive_task_time_budget(self):
        clock = Clock()
        messages = ['Propón una receta vegetariana para dos personas, sin frutos secos, en tres pasos.',
                    'Hazla para cuatro personas. Mantén las restricciones y cambia solo las cantidades.',
                    'Ahora escribe un poema de dos versos sobre el mar.', 'Gracias.']
        responses = ['1. Base. 2. Cocción. 3. Servicio.', 'Cuatro personas: el doble de cantidades.',
                     'El mar respira bajo el cielo,\ny guarda estrellas en su velo.', 'De nada.']
        with patch('time.monotonic', clock.now):
            for index,(message,response) in enumerate(zip(messages,responses)):
                self.stream(response,delay=75,clock=clock)
                events=self.turn(message)
                self.assertEqual(events[-1]['finish_reason'],'stop')
                self.assertEqual(events[-1]['task_status'],'resolved')
                evidence=self.repo.get(self.cid)['web_runs'][-1]['evidence']
                if index:
                    self.assertIsNone(self.repo.get(self.cid)['task_context'])
                    self.assertEqual(evidence['route']['kind'],'conversation')
                self.assertEqual(evidence['resolution']['counts']['inferences'],2 if index==0 else 1)
                self.assertEqual(evidence['resolution']['counts']['queries'],0)
        self.assertEqual(len(self.requests),4)
        self.assertTrue(all(request.purpose=='chat' for request in self.requests))
        self.assertTrue(all(request.timeout==120 for request in self.requests))
        self.assertEqual(self.requests[-2].turns[-1].content,messages[2])
        self.assertEqual(len(self.requests[-2].turns),1)
        self.assertFalse(any('receta' in turn.content for turn in self.requests[-1].turns))
        self.assertTrue(any(responses[0] in turn.content for turn in self.requests[1].turns))
        self.assertEqual(self.provider.generate.call_count,1)
        self.tools.execute.assert_not_called()

    def test_explicit_poem_does_not_inherit_a_misclassified_exhausted_recipe(self):
        self.repo.append(self.cid,'user','Una receta para dos personas.',request_id='seed')
        self.repo.append(self.cid,'assistant','Receta parcial...',status='timeout',request_id='seed')
        old=task('Una receta para dos personas.','read',{})
        old['progress']=Progress().document()
        old['progress']['active_seconds']=292
        self.repo.task_context(self.cid,old)
        self.stream('Dos versos completos.\nSobre el mar.')
        events=self.turn('Ahora escribe un poema de dos versos sobre el mar.')
        self.assertEqual(events[-1]['finish_reason'],'stop')
        self.assertEqual(len(self.requests),1)
        self.assertIsNone(self.repo.get(self.cid)['task_context'])

    def test_timeout_partial_is_honest_persistent_and_explicitly_resumable(self):
        self.stream('Primera parte sin terminar...',reason='timeout')
        events=self.turn('Escribe una historia breve.')
        self.assertEqual(events[-1]['finish_reason'],'timeout')
        self.assertEqual(events[-1]['task_status'],'incomplete')
        self.assertTrue(events[-1]['continuable'])
        original=self.repo.get(self.cid)['messages'][-1]
        self.assertEqual(original['status'],'timeout')
        self.assertTrue(original['continuable'])
        self.sessions=Sessions(StateStore(self.directory.name),self.provider,self.tools,AuthStore(self.store))
        self.assertTrue(self.sessions.owned(self.owner).get(self.cid)['messages'][-1]['continuable'])
        self.stream('Aquí termina la historia.')
        resumed=self.turn('',continuing=True)
        self.assertEqual(resumed[-1]['finish_reason'],'stop')
        self.assertTrue(any('Primera parte' in turn.content for turn in self.requests[-1].turns))
        self.assertEqual(self.repo.get(self.cid)['messages'][-3]['content'],original['content'])
        self.assertEqual(len(self.requests),2)
        self.assertEqual(self.provider.generate.call_count,1)

    def test_empty_timeout_has_no_continue_and_length_keeps_its_real_reason(self):
        self.stream('',reason='timeout')
        self.assertFalse(self.turn('Escribe una historia.')[-1]['continuable'])
        self.assertFalse(self.repo.get(self.cid)['messages'][-1]['continuable'])
        self.stream('Texto cortado por tokens.',reason='length')
        result=self.turn('Escribe otra historia.')[-1]
        self.assertEqual(result['finish_reason'],'length')
        self.assertTrue(result['truncated'])
        self.assertTrue(result['continuable'])

    def test_recovering_runtime_does_not_replace_the_partial_with_an_empty_error(self):
        self.stream('Texto parcial conservado.',reason='timeout')
        self.turn('Escribe una historia.')
        before=self.repo.get(self.cid)['messages']
        self.provider.ready=Mock(return_value=False)
        with self.assertRaises(ModelUnavailable):
            self.turn('',continuing=True)
        after=self.repo.get(self.cid)['messages']
        self.assertEqual(after,before)
        self.assertTrue(after[-1]['continuable'])
        self.assertFalse(self.sessions.slot.locked())


class CompletionApiTest(unittest.TestCase):
    setUp = api.CurrentTurnApiTest.setUp
    stop = api.CurrentTurnApiTest.stop
    call = api.CurrentTurnApiTest.call
    conversation = api.CurrentTurnApiTest.conversation
    enable = api.CurrentTurnApiTest.enable
    run_turn = api.CurrentTurnApiTest.run_turn

    def test_timeout_resume_authorization_reload_and_idempotency(self):
        from uuid import uuid4
        self.enable()
        provider=self.server.sessions.provider=Decisions([{'goal':'conversation','tool':'answer','arguments':{}}])
        def partial(request):
            yield ModelDelta('Un texto parcial conservado.')
            raise ModelTimeout('Synthetic deadline')
        provider.stream=Mock(side_effect=partial)
        cid=self.conversation(self.alice)
        result=self.run_turn(cid,'Propón una receta.')
        self.assertTrue(result[-1]['continuable'])
        saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
        self.assertTrue(saved['messages'][-1]['continuable'])
        self.assertEqual(saved['web_runs'][-1]['evidence']['resolution']['task_status'],'incomplete')
        # A legacy ordinary-answer quota must not prevent explicit recovery of
        # model text. No pending tool action or external operation is resumed.
        old=saved['task_context']
        old['progress']['active_seconds']=240
        self.server.sessions.owned(self.users['alice']).task_context(cid,old)
        path='/api/conversations/'+cid+'/stream'
        body={'message':'','continue':True,'submission_id':str(uuid4())}
        for actor in (self.bob,self.admin):
            self.assertEqual(self.call(path,body,actor)[0],404)
        self.assertEqual(self.call(path,body,self.alice,{'X-CSRF-Token':'bad'})[0],403)
        self.assertEqual(self.call(path,body,self.alice,{'Origin':'http://evil.example'})[0],403)
        api.chat(provider,'Final del texto.')
        status,events,_=self.call(path,body,self.alice)
        self.assertEqual(status,200)
        self.assertEqual(events[-1]['finish_reason'],'stop')
        count=provider.stream.call_count
        replay=self.call(path,body,self.alice)[1]
        self.assertTrue(replay[-1]['replayed'])
        self.assertEqual(provider.stream.call_count,count)
        self.assertFalse(self.server.sessions.slot.locked())
