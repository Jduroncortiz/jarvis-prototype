"""Synthetic owned turns; no model-quality or engine-availability claims."""
import json
import time
import unittest
from unittest.mock import Mock

from jarvis.core.adaptive import Resolver
from jarvis.core.task import task
from jarvis.core.web_resolution import recovery
from test_adaptive_core import Decisions, search, judgment, page
import test_adaptive_sessions as fixtures
from test_resource_request import RecordingProvider


class TechnicalRecoveryTest(unittest.TestCase):
    def test_indirect_retrieval_without_source_flag_uses_single_engine_alternative(self):
        from jarvis.core.web_resolution import source_requirement
        for message in ('Me gustaría que buscaras un recurso público con esas palabras.',
                        'I would like you to look up a public resource with those words.'):
            self.assertIsNone(source_requirement(message))
            for errors in ([],['duckduckgo:captcha']):
                provider=Decisions([])
                tools=Mock(side_effect=[{'found':[],'read':[],'errors':errors},
                                        {'found':[],'read':[],'errors':[]}])
                resolver=Resolver(provider,tools,Mock(),lambda:None,Mock(),
                    {'steps':3,'queries':3,'inferences':3},'owned',time.monotonic()+10)
                events=list(resolver.run(message,initial=search('public synthetic resource','bing')))
                self.assertEqual([c.args[0]['arguments']['engine'] for c in tools.call_args_list],['bing','duckduckgo'])
                self.assertEqual(provider.requests,[])
                self.assertEqual(events[-1]['resolution']['reason'],'no_search_content')

    def test_empty_selected_engine_tries_other_without_revision(self):
        for errors in ([], ['bing:captcha'], ['duckduckgo:captcha']):
            with self.subTest(errors=errors):
                action = search('public synthetic song', 'bing')
                result = recovery(action, {'found':[], 'read':[], 'errors':errors}, set(), required=True)
                self.assertIsInstance(result, dict)
                self.assertEqual(result['arguments']['engine'], 'duckduckgo')

    def test_greeting_prefix_is_not_a_complete_greeting(self):
        from jarvis.core.conversation_flow import authored_route
        for message in ('Hola, busca documentación primaria', 'Hello, find a song link',
                        'Hola, ¿qué tiempo hace hoy?', 'Hello, how is the weather today?'):
            self.assertIsNone(authored_route(message, {}))
        for message in ('¡Hola!', 'Hola. ¿Qué tal te va hoy?', 'Hello, how are you doing today?',
                        'Hola, Ana, ¿qué tal?', 'Hello, Sam, how are you today?'):
            self.assertEqual(authored_route(message,{}),'greeting')

    def test_no_content_after_both_engines_is_explicit_not_llm(self):
        provider = Decisions([])
        tools = Mock(return_value={'found':[], 'read':[], 'errors':[]})
        resolver = Resolver(provider, tools, Mock(), lambda:None, Mock(),
            {'steps':3,'queries':3,'inferences':3}, 'synthetic', time.monotonic()+10)
        events = list(resolver.run('Find a link to a public song', initial=search('public song', 'bing')))
        self.assertEqual([c.args[0]['arguments']['engine'] for c in tools.call_args_list], ['bing','duckduckgo'])
        self.assertEqual(provider.requests, [])
        self.assertEqual(events[-1]['state'], 'failed')
        self.assertEqual(events[-1]['resolution']['reason'], 'no_search_content')

    def test_current_request_persisted_even_when_model_says_continue_and_tool_fails(self):
        old = task('Hello', 'conversation', {}, 0)
        provider = Decisions([{'relation':'continue','goal':'general', **search('public synthetic song','both')}])
        resolver = Resolver(provider, Mock(return_value={'found':[], 'read':[], 'errors':[]}), Mock(),
            lambda:None, Mock(), {'steps':3,'queries':3,'inferences':3}, 'owned', time.monotonic()+10)
        message = 'I would like you to find a link to a public song'
        list(resolver.run(message, {'task':old,'turn':1}))
        self.assertEqual(resolver.task['need'], message)
        self.assertEqual(resolver.task['current_request'], message)
        self.assertEqual(resolver.task['original_request'], 'Hello')


class GreetingSearchApiTest(unittest.TestCase):
    setUp=fixtures.AdaptiveApiTest.setUp
    stop=fixtures.AdaptiveApiTest.stop
    call=fixtures.AdaptiveApiTest.call
    conversation=fixtures.AdaptiveApiTest.conversation
    enable=fixtures.AdaptiveApiTest.enable

    def test_legacy_greeting_quota_is_not_a_new_request_budget(self):
        self.enable()
        cid=self.conversation(self.alice)
        old=task('Hello','conversation',{},0)
        from jarvis.core.clarifications import Progress
        progress=Progress()
        progress.value['active_seconds']=237
        old['progress']=progress.document()
        self.server.sessions.owned(self.users['alice']).task_context(cid,old)
        provider=self.server.sessions.provider=RecordingProvider([{'goal':'general',**search('public song','both')}])
        self.server.sessions.tools=Mock(execute=Mock(return_value={'found':[],'read':[],'errors':[]}))
        status,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':'Find a link to a public song.'},self.alice)
        self.assertEqual(status,200)
        self.assertEqual(events[-1]['code'],'no_search_content')
        self.assertEqual([r.purpose for r in provider.requests],['plan'])
        self.assertGreater(provider.requests[0].timeout,10)
        saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]['task_context']
        self.assertNotEqual(saved['id'],old['id'])
        self.assertLess(saved['progress']['active_seconds'],5)

    def test_greeting_then_indirect_request_reloaded_and_isolated(self):
        self.enable()
        for greeting, message in (
            ('Hola', 'Me gustaría que me dieras un enlace a una canción pública.'),
            ('Hello!', 'I would like you to give me a link to a public song.'),
            ('Hola, Alba, ¿sí? ¿qué tal te va hoy?', 'Me gustaría que buscaras un recurso público con esas palabras.'),
            ('Hello, Sam, how are you doing today?', 'I would like you to look up a public resource with those words.')):
            for success in (False, True):
                with self.subTest(greeting=greeting,success=success):
                    provider=self.server.sessions.provider=RecordingProvider([])
                    cid=self.conversation(self.alice)
                    status,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':greeting},self.alice)
                    self.assertEqual(status,200)
                    self.assertEqual(events[-1]['finish_reason'],'stop')
                    self.assertEqual(provider.requests, [])
                    self.assertEqual(len(provider.streamed),1)
                    self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
                    # Fetch again from SQLite, as a reloaded browser does.
                    self.call('/api/conversations/'+cid,actor=self.alice)
                    decisions=[{'goal':'general',**search('public synthetic song','bing')}]
                    if success: decisions.append(judgment())
                    provider=self.server.sessions.provider=RecordingProvider(decisions)
                    self.server.sessions.tools=Mock(execute=Mock(side_effect=[
                        {'found':[],'read':[],'errors':['bing:captcha']},
                        page() if success else {'found':[],'read':[],'errors':['duckduckgo:blocked']}]))
                    status,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':message},self.alice)
                    self.assertEqual(status,200)
                    self.assertEqual([r.purpose for r in provider.requests], ['plan','evaluate'] if success else ['plan'])
                    self.assertEqual(events[-1]['finish_reason'], 'stop' if success else 'error')
                    doc=self.call('/api/conversations/'+cid,actor=self.alice)[1]
                    self.assertEqual(doc['task_context']['need'],message)
                    self.assertEqual(doc['task_context']['current_request'],message)
                    evidence=doc['web_runs'][-1]['evidence']
                    self.assertTrue(evidence['permission'])
                    self.assertEqual(evidence['resolution']['counts']['queries'],2)
                    self.assertNotIn('Hello',provider.requests[0].message)


if __name__=='__main__': unittest.main()
