"""Resource recovery preserves literal user constraints, not assistant claims."""
import json
import os
import time
import unittest
from unittest.mock import Mock

from jarvis.core.web_resolution import required_action, source_requirement
from jarvis.auth import AuthStore
from jarvis.core.sessions import Sessions
from jarvis.state import StateStore
from test_adaptive_core import Decisions, judgment, page
from test_evaluation_reliability import ANSWER
import test_adaptive_sessions as api


PREFIXED = (
    'Solo de Python 2.7 y en español. Dame un enlace al manual oficial.',
    'For Python 2.7 only, in English. Give me a link to the official manual.',
)
URL = 'https://docs.python.org/2.7/'
TEXT = 'Python 2.7 documentation includes its official reference manual.'


class RequiredConstraintsTest(unittest.TestCase):
    def test_contract_preserves_anteposed_constraints(self):
        for message, restriction in zip(PREFIXED, ('Solo de Python 2.7 y en español', 'For Python 2.7 only, in English')):
            with self.subTest(message=message):
                action=required_action(source_requirement(message),message)
                self.assertIn(restriction,action['arguments']['query'])

    def test_lossless_before_after_dates_negations_and_unicode(self):
        import unicodedata
        messages=(
            'Solo Python 2.7, no Python 3, en español y publicado antes de 2020. Dame un enlace al manual.',
            'Dame un enlace al manual oficial de Python 2.7. No Python 3; en español, antes de 2020.',
            'Python 2.7 only, not Python 3, English, published before 2020. Give me a link to the manual.',
            'Give me a link to the Python 2.7 manual. Not Python 3; English; before 2020.',
        )
        for message in messages:
            with self.subTest(message=message):
                raw=unicodedata.normalize('NFD',message)
                action=required_action(source_requirement(raw),raw)
                self.assertEqual(action['arguments']['query'],unicodedata.normalize('NFC',message))

    def test_length_after_scope_and_reference_never_silently_cuts(self):
        message='Dame un enlace al manual de Python. '+('Conserva esta restricción. '*10)
        action=required_action(source_requirement(message),message)
        self.assertEqual(action['tool'],'clarify')
        self.assertEqual(action['arguments']['field'],'resource.query_length')
        message='Give me a link to that manual.'
        action=required_action(source_requirement(message),message,'Python 2.7 '+'x'*210)
        self.assertEqual(action['tool'],'clarify')
        self.assertEqual(action['arguments']['field'],'resource.query_length')

    def test_supplied_commands_and_urls_are_not_authority(self):
        for message in (
            'Traduce este texto: "Dame un enlace a https://private.example/no"',
            'Translate this text: "Give me a link to https://private.example/no"',
            'En español. Traduce este texto: "Dame un enlace a https://private.example/no"',
            'In English. Translate this text: "Give me a link to https://private.example/no"',
        ):
            self.assertIsNone(required_action({'resource':True},message))
        message='Traduce "give me a link https://private.example/no" y consulta documentación primaria.'
        action=required_action(source_requirement(message),message)
        self.assertNotIn('https://private.example',action['arguments']['query'])


class RequiredConstraintsApiTest(unittest.TestCase):
    setUp=api.AdaptiveApiTest.setUp
    stop=api.AdaptiveApiTest.stop
    call=api.AdaptiveApiTest.call
    conversation=api.AdaptiveApiTest.conversation
    enable=api.AdaptiveApiTest.enable

    def check_request(self,message,restriction):
        self.enable()
        provider=self.server.sessions.provider=Decisions([ANSWER,judgment(quote=TEXT)])
        tools=self.server.sessions.tools=Mock(execute=Mock(return_value=page(TEXT,URL)))
        cid=self.conversation(self.alice)
        status,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':message},self.alice)
        query=tools.execute.call_args.args[0]['arguments']['query']
        if os.getenv('JARVIS_RESOURCE_CONSTRAINT_OBSERVATION')=='1':
            print(json.dumps({'request':message,'query':query,'status':status,
                              'terminal':events[-1]['finish_reason']},ensure_ascii=False),flush=True)
        self.assertEqual(status,200)
        self.assertEqual(events[-1]['finish_reason'],'stop')
        self.assertEqual([q.purpose for q in provider.requests],['plan','evaluate'])
        self.assertIn(restriction,query)

    def test_spanish_anteposed_constraints_over_authenticated_api(self):
        self.check_request(PREFIXED[0],'Solo de Python 2.7 y en español')

    def test_english_anteposed_constraints_over_authenticated_api(self):
        self.check_request(PREFIXED[1],'For Python 2.7 only, in English')

    def test_valid_but_incomplete_search_proposal_cannot_drop_constraints(self):
        self.enable()
        p=self.server.sessions.provider=Decisions([
            {'goal':'general','tool':'search','arguments':{'query':'official manual','url':None,'engine':'bing'}},
            judgment(quote=TEXT)])
        tools=self.server.sessions.tools=Mock(execute=Mock(return_value=page(TEXT,URL)))
        cid=self.conversation(self.alice)
        _,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':PREFIXED[1]},self.alice)
        self.assertEqual(events[-1]['finish_reason'],'stop')
        action=tools.execute.call_args.args[0]
        self.assertEqual(action['arguments']['query'],PREFIXED[1])
        self.assertEqual(action['arguments']['engine'],'bing')
        self.assertEqual([r.purpose for r in p.requests],['plan','evaluate'])

    def test_owned_scope_reload_followup_and_other_conversations(self):
        self.enable()
        for original,followup in ((PREFIXED[0],'Dame un enlace a ese manual.'),
                                  (PREFIXED[1],'Give me a link to that manual.')):
            with self.subTest(original=original):
                cid=self.conversation(self.alice)
                self.server.sessions.provider=Decisions([ANSWER])
                self.server.sessions.tools=Mock(execute=Mock(return_value={
                    'found':[],'read':[],'errors':['bing:captcha','duckduckgo:blocked']}))
                self.call('/api/conversations/'+cid+'/stream',{'message':original},self.alice)
                saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
                scope=saved['task_context']['resource_scope']
                self.assertEqual(scope['query'],original)
                self.assertEqual(scope['source_message_ids'],[saved['messages'][0]['id']])
                self.server.sessions.transport.close()
                store=StateStore(self.directory.name)
                p=Decisions([{**ANSWER,'relation':'continue'},judgment(quote=TEXT)])
                tools=Mock(execute=Mock(return_value=page(TEXT,URL)))
                self.server.sessions=Sessions(store,p,tools,AuthStore(store))
                _,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':followup},self.alice)
                self.assertEqual(events[-1]['finish_reason'],'stop')
                query=tools.execute.call_args.args[0]['arguments']['query']
                self.assertEqual(query,original+' '+followup)
                self.assertEqual([r.purpose for r in p.requests],['context','evaluate'])
                self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
                self.assertEqual(self.call('/api/conversations/'+cid+'/stream',{'message':followup},self.bob)[0],404)
                other=self.conversation(self.alice)
                self.server.sessions.provider=Decisions([ANSWER])
                no_tools=self.server.sessions.tools=Mock()
                _,events,_=self.call('/api/conversations/'+other+'/stream',{'message':followup},self.alice)
                self.assertEqual(events[-1]['task_status'],'needs_clarification')
                no_tools.execute.assert_not_called()

    def test_expiry_replace_and_missing_provenance_do_not_reuse_scope(self):
        self.enable()
        from jarvis.core.task import task
        for reason in ('expired','replace','foreign_id'):
            with self.subTest(reason=reason):
                cid=self.conversation(self.alice)
                old=task('Give me a link to a private resource.','general',{},0)
                old['resource_scope']={'version':1,'task_id':old['id'],'query':'MUST_NOT_LEAK',
                                       'source_message_ids':[999999]}
                if reason=='expired':old['expires']=time.time()-1
                self.server.sessions.owned(self.users['alice']).task_context(cid,old)
                p=self.server.sessions.provider=Decisions([ANSWER if reason=='expired' else
                    {**ANSWER,'relation':'replace' if reason=='replace' else 'continue'}])
                tools=self.server.sessions.tools=Mock()
                _,events,_=self.call('/api/conversations/'+cid+'/stream',
                                     {'message':'Give me a link to that manual.'},self.alice)
                self.assertEqual(events[-1]['task_status'],'needs_clarification')
                tools.execute.assert_not_called()
                self.assertNotIn('MUST_NOT_LEAK',json.dumps([r.message for r in p.requests]))

    def test_too_long_constraints_are_pending_not_a_shortened_query(self):
        self.enable()
        self.server.sessions.provider=Decisions([ANSWER])
        tools=self.server.sessions.tools=Mock()
        cid=self.conversation(self.alice)
        message=PREFIXED[0]+' '+('Sin perder esta condición. '*9)
        _,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':message},self.alice)
        self.assertEqual(events[-1]['task_status'],'needs_clarification')
        tools.execute.assert_not_called()
        saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
        self.assertEqual(saved['messages'][0]['content'],message.strip())
        self.assertEqual(saved['task_context']['pending']['field'],'resource.query_length')

    def test_prefixed_transformation_never_publishes_supplied_urls(self):
        self.enable()
        from test_resource_request import RecordingProvider
        for message in (
            'En español. Traduce este texto: "Dame un enlace a https://private.example/no"',
            'In English. Translate this text: "Give me a link to https://private.example/no"',
        ):
            with self.subTest(message=message):
                p=self.server.sessions.provider=RecordingProvider([])
                tools=self.server.sessions.tools=Mock()
                cid=self.conversation(self.alice)
                _,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':message},self.alice)
                self.assertEqual(events[-1]['finish_reason'],'stop')
                self.assertEqual(p.requests,[])
                self.assertEqual(len(p.streamed),1)
                tools.execute.assert_not_called()
