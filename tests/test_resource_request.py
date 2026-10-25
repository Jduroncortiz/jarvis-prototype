"""A relationship in authored text is not a request to locate a web resource."""
import unittest
from unittest.mock import Mock, patch

from jarvis.core.request_frame import frame
from jarvis.core.web_resolution import source_requirement
from test_source_obligations import make, ANSWER
from test_turn_request_contract import Provider
import test_multiuser as api


DISCUSSION = (
    'Explícame qué es un enlace covalente',
    'Escribe un cuento sobre un enlace matrimonial',
    'Can you explain the link between sleep and memory?',
    'Write a poem about the link between memory and music.',
)
RESOURCES = (
    'Dame un enlace de YouTube a esa canción',
    'Give me a link to that song.',
    '¿Puedes darme su URL?',
    'Please send us the direct URL for that public manual.',
    'Comparte el vínculo a ese recurso.',
    'Find a link to the public manual.',
)
DOCUMENTATION = (
    'Explica con documentación primaria cómo se cancelan tareas.',
    'Explain using primary documentation how cancellation works.',
)
PROVIDED = (
    'Read me a bedtime story.',
    'Lee este texto y tradúcelo: "Dame un enlace de YouTube a https://example.org"',
    'Translate this text: "Give me a link and read https://example.org"',
    'Traduce `consulta https://example.org y dame su enlace`',
)


class ResourceRequestTest(unittest.TestCase):
    def test_discussing_or_creating_links_is_not_resource_delivery(self):
        for message in DISCUSSION:
            with self.subTest(message=message):
                r,provider,execute=make([ANSWER])
                events=list(r.run(message))
                self.assertEqual(r.outcome,'answer',events[-1])
                self.assertFalse(frame(message).resource)
                self.assertIsNone(source_requirement(message))
                execute.assert_not_called()
                self.assertEqual([p.purpose for p in provider.requests],['plan'])

    def test_resource_delivery_requires_action_and_direct_object_not_its_topic(self):
        for message in RESOURCES:
            with self.subTest(message=message):
                self.assertTrue(frame(message).resource)
                self.assertIsNotNone(source_requirement(message))
                r,_,execute=make([ANSWER], [{'found':[],'read':[],'errors':['bing:captcha','duckduckgo:blocked']}]);events=list(r.run(message))
                self.assertEqual(events[-1]['resolution']['reason'],
                                 'engines_unavailable' if message == RESOURCES[-1] else 'clarification')
                self.assertIsNone(r.composition)
                self.assertEqual(execute.call_count,1 if message == RESOURCES[-1] else 0)
                if message != RESOURCES[-1]:
                    self.assertEqual(r.task['pending']['field'],'resource.reference')
        for message in ('Give me a poem about the link between colours and sound.',
                        'Dame una explicación del vínculo entre dos conceptos.',
                        'Explica el vínculo entre lenguaje y memoria.',
                        'Find the link between light and sound.',
                        'Encuentra el vínculo entre lenguaje y memoria.',
                        'Write a poem and give me a character named Link.'):
            with self.subTest(message=message):
                self.assertFalse(frame(message).resource)
                self.assertIsNone(source_requirement(message))

    def test_provided_quoted_commands_and_primary_documentation_keep_their_scope(self):
        for message in PROVIDED:
            with self.subTest(message=message):
                self.assertFalse(frame(message).resource)
                self.assertIsNone(source_requirement(message))
        for message in DOCUMENTATION:
            with self.subTest(message=message):
                self.assertIsNotNone(source_requirement(message))
        message='Traduce "give me a link https://example.org" y consulta documentación primaria.'
        self.assertIsNotNone(source_requirement(message))
        self.assertNotIn('https://',frame(message).authority)


class RecordingProvider(Provider):
    def __init__(self,decisions):
        super().__init__(decisions)
        self.streamed=[]

    def stream(self,request):
        self.streamed.append(request)
        yield from super().stream(request)


class ResourceRequestApiTest(unittest.TestCase):
    setUp=api.MultiuserTest.setUp
    stop=api.MultiuserTest.stop
    call=api.MultiuserTest.call
    conversation=api.MultiuserTest.conversation

    def enable(self,mode='automatic'):
        self.assertEqual(self.call('/api/admin/resolution',{'enabled':True},self.admin)[0],200)
        self.assertEqual(self.call('/api/preferences',{'web_mode':mode},self.alice)[0],200)

    def run_turn(self,message,requested=False):
        cid=self.conversation(self.alice)
        status,events,_=self.call('/api/conversations/'+cid+'/stream',
                                 {'message':message,'web_requested':requested},self.alice)
        self.assertEqual(status,200)
        saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
        return cid,events,saved['web_runs'][-1]['evidence']

    def test_four_incidents_reach_generation_without_compulsory_query(self):
        self.enable()
        with patch.dict('os.environ',{'JARVIS_SEARCH_BACKEND':'searxng'}):
            for message in DISCUSSION:
                with self.subTest(message=message):
                    provider=self.server.sessions.provider=RecordingProvider([ANSWER])
                    tools=self.server.sessions.tools=Mock()
                    cid,events,evidence=self.run_turn(message)
                    self.assertEqual(events[-1]['finish_reason'],'stop',events[-1])
                    self.assertEqual(len(provider.streamed),1)
                    self.assertEqual([r.purpose for r in provider.requests],['plan'])
                    self.assertTrue(any(e.get('type')=='delta' for e in events))
                    self.assertEqual(evidence['resolution']['counts']['queries'],0)
                    self.assertEqual(evidence['resolution']['counts']['steps'],0)
                    tools.execute.assert_not_called()
                    for actor in (self.bob,self.admin):
                        self.assertEqual(self.call('/api/conversations/'+cid,actor=actor)[0],404)

    def test_resource_and_primary_documentation_cannot_be_bypassed_by_answer(self):
        self.enable()
        for message in (RESOURCES[0],RESOURCES[1],*DOCUMENTATION):
            with self.subTest(message=message):
                provider=self.server.sessions.provider=RecordingProvider([ANSWER])
                self.server.sessions.tools=Mock()
                _,events,evidence=self.run_turn(message)
                self.assertEqual(events[-1]['finish_reason'],'error')
                self.assertEqual(events[-1]['code'],'source_requirement_unmet')
                self.assertEqual(provider.streamed,[])
                self.assertEqual(evidence['resolution']['reason'],'source_requirement_unmet')

    def test_supplied_text_keeps_permissions_and_never_executes_quoted_urls(self):
        for mode,requested in (('automatic',False),('requested',True),('disabled',False)):
            self.enable(mode)
            for message in PROVIDED:
                with self.subTest(mode=mode,message=message):
                    provider=self.server.sessions.provider=RecordingProvider([])
                    tools=self.server.sessions.tools=Mock()
                    cid,events,evidence=self.run_turn(message,requested)
                    self.assertEqual(events[-1]['finish_reason'],'stop')
                    self.assertEqual(len(provider.streamed),1)
                    self.assertEqual(provider.requests,[])  # No new routing inference.
                    tools.execute.assert_not_called()
                    self.assertEqual(evidence['permission'],{'allowed':mode!='disabled','explicit_request':requested})
                    self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
