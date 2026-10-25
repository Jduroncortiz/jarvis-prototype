"""Indirect delivery requests are distinct from discussions and quoted data."""
import json
import os
import unittest
from unittest.mock import Mock

from jarvis.core.request_frame import frame
from jarvis.core.web_resolution import source_requirement
from test_source_obligations import ANSWER, make
from test_resource_request import DISCUSSION, DOCUMENTATION, RecordingProvider
import test_resource_request as previous


EXACT = 'Me gustaría que me dieras un enlace de YouTube a una de sus canciones'
INDIRECT = (
    EXACT,
    'Me gustaría que me compartieras la URL de ese recurso.',
    'Querría que me enviaras un enlace al manual.',
    'Quisiera que me dieras un enlace a ese recurso.',
    'Me gustaría recibir un enlace a esa canción.',
    'I would like you to give me a link to one of their songs.',
    'We would like you to share the URL of that resource.',
)
NON_RESOURCE = (
    'Me gustaría que me explicaras el enlace entre sueño y memoria.',
    'Me gustaría que me escribieras un cuento sobre un enlace matrimonial.',
    'Me gustaría que me dieras una explicación del vínculo entre dos conceptos.',
    'I would like you to explain the link between sleep and memory.',
    'I would like you to write a poem about the link between memory and music.',
    'I would like you to give me a poem about the link between memory and music.',
    'No me gustaría que me dieras un enlace; explica la relación.',
    'I do not want you to give me a link.',
)


class IndirectResourceContractTest(unittest.TestCase):
    def test_indirect_delivery_requires_locating_a_resource(self):
        for message in INDIRECT:
            with self.subTest(message=message):
                self.assertTrue(frame(message).resource)
                self.assertEqual(source_requirement(message),
                    {'kind':'search','url':None,'origin':'user_request','resource':True})
                resolver,provider,tools=make([ANSWER],[{'found':[],'read':[],'errors':['bing:captcha','duckduckgo:blocked']}]);events=list(resolver.run(message))
                self.assertEqual(events[-1]['resolution']['reason'],
                                 'engines_unavailable' if message == INDIRECT[2] else 'clarification')
                self.assertIsNone(resolver.composition)
                self.assertEqual(tools.call_count,1 if message == INDIRECT[2] else 0)
                self.assertEqual(len(provider.requests),1)

    def test_indirect_wrapper_does_not_turn_a_topic_into_a_resource(self):
        for message in (*DISCUSSION,*NON_RESOURCE):
            with self.subTest(message=message):
                self.assertFalse(frame(message).resource)
                self.assertIsNone(source_requirement(message))
                resolver,_,tools=make([ANSWER]);list(resolver.run(message))
                self.assertEqual(resolver.outcome,'answer')
                tools.assert_not_called()
        for message in DOCUMENTATION:
            self.assertIsNotNone(source_requirement(message))


class IndirectResourceApiTest(unittest.TestCase):
    setUp=previous.ResourceRequestApiTest.setUp
    stop=previous.ResourceRequestApiTest.stop
    call=previous.ResourceRequestApiTest.call
    conversation=previous.ResourceRequestApiTest.conversation
    enable=previous.ResourceRequestApiTest.enable

    def observe(self,message,decisions,requested=False):
        provider=self.server.sessions.provider=RecordingProvider(decisions)
        tools=self.server.sessions.tools=Mock()
        cid=self.conversation(self.alice)
        status,events,_=self.call('/api/conversations/'+cid+'/stream',
            {'message':message,'web_requested':requested},self.alice)
        self.assertEqual(status,200)
        evidence=self.call('/api/conversations/'+cid,actor=self.alice)[1]['web_runs'][-1]['evidence']
        done=events[-1]
        observation={'message':message,'frame.resource':frame(message).resource,
            'source_requirement':source_requirement(message),'http_status':status,
            'finish_reason':done['finish_reason'],'code':done.get('code'),
            'generation_calls':len(provider.streamed),'planning_calls':len(provider.requests),
            'queries':evidence.get('resolution',{}).get('counts',{}).get('queries',0),
            'permission':evidence['permission']}
        tools.execute.assert_not_called()
        self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
        self.assertEqual(self.call('/api/conversations/'+cid,actor=self.admin)[0],404)
        return observation

    def test_exact_incident_observation(self):
        self.enable()
        result=self.observe(EXACT,[ANSWER])
        if os.getenv('JARVIS_TEST_RESOURCE_OBSERVATION')=='1':
            print('INDIRECT_OBSERVATION '+json.dumps(result,ensure_ascii=False),flush=True)
        self.assertEqual(result['finish_reason'],'error',result)
        self.assertEqual(result['code'],'source_requirement_unmet')
        self.assertTrue(result['frame.resource'])
        self.assertEqual(result['generation_calls'],0)
        self.assertEqual(result['planning_calls'],1)

    def test_indirect_delivery_variants_are_not_unverified_generation(self):
        self.enable()
        for message in INDIRECT[1:]:
            with self.subTest(message=message):
                result=self.observe(message,[ANSWER])
                self.assertEqual(result['code'],'source_requirement_unmet',result)
                self.assertEqual(result['generation_calls'],0)

    def test_indirect_discussion_and_quoted_request_remain_local(self):
        self.enable()
        for message in NON_RESOURCE:
            with self.subTest(message=message):
                result=self.observe(message,[ANSWER])
                self.assertEqual(result['finish_reason'],'stop',result)
                self.assertEqual(result['generation_calls'],1)
        for mode,requested in (('automatic',False),('requested',True),('disabled',False)):
            self.enable(mode)
            for message in ('Traduce este texto: "'+EXACT+' https://example.org"',
                            'Translate this text: "I would like you to give me a link https://example.org"'):
                with self.subTest(mode=mode,message=message):
                    result=self.observe(message,[],requested)
                    self.assertFalse(result['frame.resource'])
                    self.assertIsNone(result['source_requirement'])
                    self.assertEqual(result['finish_reason'],'stop')
                    self.assertEqual(result['generation_calls'],1)
                    self.assertEqual(result['planning_calls'],0)
                    self.assertEqual(result['permission'],{'allowed':mode!='disabled','explicit_request':requested})
