"""A pronoun elsewhere in the request is not an unresolved resource target."""
import json
import os
import unittest
from unittest.mock import Mock
from jarvis.auth import AuthStore
from jarvis.core.sessions import Sessions
from jarvis.state import StateStore

from jarvis.core.web_resolution import required_action, source_requirement
from test_adaptive_core import Decisions, judgment, page
from test_evaluation_reliability import ANSWER
import test_adaptive_sessions as api


REQUESTS = (
    'Dame un enlace al manual oficial de Python que explique sus generadores.',
    'Give me a link to the official Python documentation that explains asyncio.',
)
URL = 'https://docs.python.org/3/'
TEXT = 'The official Python documentation describes generators and asyncio.'
SEARCHES = ('manual oficial Python generadores','Python asyncio documentation')


class ResourceReferenceApiTest(unittest.TestCase):
    setUp=api.AdaptiveApiTest.setUp
    stop=api.AdaptiveApiTest.stop
    call=api.AdaptiveApiTest.call
    conversation=api.AdaptiveApiTest.conversation
    enable=api.AdaptiveApiTest.enable

    def check_request(self,index,tool):
        self.enable()
        proposal={k:v for k,v in ANSWER.items() if k!='request_kind'} if tool=='answer' else {
            'goal':'general','tool':'search','arguments':{'query':SEARCHES[index],'url':None}}
        p=self.server.sessions.provider=Decisions([proposal,judgment(quote=TEXT)])
        tools=self.server.sessions.tools=Mock(execute=Mock(return_value=page(TEXT,URL)))
        cid=self.conversation(self.alice)
        status,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':REQUESTS[index]},self.alice)
        saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
        if os.getenv('JARVIS_RESOURCE_REFERENCE_OBSERVATION')=='1':
            print(json.dumps({'language':'es' if index==0 else 'en','proposal':tool,'request':REQUESTS[index],
                'http_status':status,'finish_reason':events[-1]['finish_reason'],
                'task_status':events[-1].get('task_status'),
                'pending_field':((saved.get('task_context') or {}).get('pending') or {}).get('field'),
                'queries':saved['web_runs'][-1]['evidence']['resolution']['counts']['queries'],
                'actions':[c.args[0] for c in tools.execute.call_args_list]},ensure_ascii=False),flush=True)
        self.assertEqual(status,200)
        self.assertEqual(events[-1]['task_status'],'resolved')
        self.assertEqual(tools.execute.call_count,1)
        query=tools.execute.call_args.args[0]['arguments']['query']
        self.assertIn('Python',query)
        self.assertIn('generadores' if index==0 else 'asyncio',query)
        self.assertEqual([r.purpose for r in p.requests],['plan','evaluate'])

    def test_es_answer_local_subject_is_not_missing(self):self.check_request(0,'answer')
    def test_es_search_local_subject_is_not_missing(self):self.check_request(0,'search')
    def test_en_answer_local_subject_is_not_missing(self):self.check_request(1,'answer')
    def test_en_search_local_subject_is_not_missing(self):self.check_request(1,'search')

    def test_reload_does_not_bind_local_pronoun_to_old_or_foreign_scope(self):
        self.enable()
        cid=self.conversation(self.alice)
        self.server.sessions.provider=Decisions([ANSWER])
        self.server.sessions.tools=Mock(execute=Mock(return_value={
            'found':[],'read':[],'errors':['bing:captcha','duckduckgo:blocked']}))
        self.call('/api/conversations/'+cid+'/stream',{'message':'Dame un enlace al manual de SQLite.'},self.alice)
        self.server.sessions.transport.close()
        store=StateStore(self.directory.name)
        p=Decisions([{**ANSWER,'relation':'continue'},judgment(quote=TEXT)])
        tools=Mock(execute=Mock(return_value=page(TEXT,URL)))
        self.server.sessions=Sessions(store,p,tools,AuthStore(store))
        _,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':REQUESTS[0]},self.alice)
        self.assertEqual(events[-1]['task_status'],'resolved')
        self.assertEqual(tools.execute.call_args.args[0]['arguments']['query'],REQUESTS[0])
        self.assertEqual([r.purpose for r in p.requests],['context','evaluate'])
        saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
        self.assertEqual(saved['task_context']['resource_scope']['query'],REQUESTS[0])
        self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
        self.assertEqual(self.call('/api/conversations/'+cid,actor=self.admin)[0],404)


class ResourceReferenceContractTest(unittest.TestCase):
    def test_pronouns_outside_target_do_not_require_previous_task(self):
        for message in REQUESTS:
            with self.subTest(message=message):
                action=required_action(source_requirement(message),message)
                self.assertEqual(action['tool'],'search')
                self.assertEqual(action['arguments']['query'],message)

    def test_local_binding_is_not_a_python_exception(self):
        from jarvis.core.request_frame import needs_resource_reference
        for subject in ('Python 2.7','SQLite','Rust 1.75'):
            for message in (
                f'Dame un enlace a la documentación de {subject} y a sus ejemplos.',
                f'Give me a link that explains {subject} and how it works.',
                f'Dame un enlace a ese manual sobre {subject}.',
                f'Give me a link to one of their manuals about {subject}.',
                f'Give me a link to that manual of that project about {subject}.',
                f'Sobre {subject}. Dame su URL.',
            ):
                with self.subTest(message=message):
                    self.assertFalse(needs_resource_reference(message))
                    action=required_action(source_requirement(message),message)
                    self.assertEqual(action['tool'],'search')
                    self.assertEqual(action['arguments']['query'],message)

    def test_genuinely_unbound_targets_still_clarify(self):
        from jarvis.core.request_frame import needs_resource_reference
        for message in (
            'Dame un enlace a ese manual.', 'Give me a link to that manual in English.',
            'Dame su URL.', 'Give me its URL.', 'Give me a link to one of their manuals.',
            'Dame un enlace de YouTube a una de sus canciones.',
            'En español. Dame un enlace a ese manual.',
            'In English. Give me a link to that manual.',
            'Antes de 2020. Dame un enlace a ese manual.',
            'Not Python 3.0. Give me its URL.',
        ):
            with self.subTest(message=message):
                self.assertTrue(needs_resource_reference(message))
                action=required_action(source_requirement(message),message)
                self.assertEqual(action['tool'],'clarify')
                self.assertEqual(action['arguments']['field'],'resource.reference')
                resolved=required_action(source_requirement(message),message,'Manual de SQLite en español.')
                self.assertEqual(resolved['tool'],'search')
                self.assertIn(message,resolved['arguments']['query'])
