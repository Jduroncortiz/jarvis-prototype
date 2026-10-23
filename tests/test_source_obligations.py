import time
import unittest
from unittest.mock import Mock

from jarvis.core.adaptive import Resolver
from jarvis.core.task import task
from test_adaptive_core import Decisions, page, judgment
import test_multiuser as api
from jarvis.core.sessions import Sessions
from jarvis.state import StateStore
from jarvis.auth import AuthStore


URL = 'https://docs.python.org/3/library/asyncio-task.html'
ANSWER = {'goal':'conversation','request_kind':'respond','tool':'answer','arguments':{},'delivery':'compose'}


def make(decisions, results=()):
    p=Decisions(decisions);execute=Mock(side_effect=results)
    r=Resolver(p,execute,Mock(),lambda:None,Mock(),{'steps':3,'queries':3,'inferences':3},'owned',time.monotonic()+10)
    return r,p,execute


class SourceObligationTest(unittest.TestCase):
    def test_source_nouns_inside_authored_text_are_not_consultation_requests(self):
        for message in ('Escribe un cuento sobre documentos mágicos.', 'Write a poem about pages and sources.'):
            r,_,execute=make([ANSWER])
            list(r.run(message))
            self.assertEqual(r.outcome,'answer')
            execute.assert_not_called()

    def test_failed_read_then_formally_valid_compose_cannot_erase_requirement(self):
        r,p,execute=make([ANSWER],[{'found':[],'read':[],'errors':['http_503']}])
        events=list(r.run('Read '+URL+' and explain cancellation.',initial={'tool':'read','query':'explain cancellation','url':URL},allowed_urls=[URL]))
        self.assertNotEqual(r.outcome,'answer')
        self.assertEqual(events[-1]['resolution']['reason'],'source_requirement_unmet')
        self.assertIn('leer',r.reply)
        self.assertEqual(execute.call_count,1)
        self.assertEqual([q.purpose for q in p.requests],['revise'])

    def test_failed_lookup_then_answer_is_not_source_verification(self):
        r,_,_=make([ANSWER],[{'found':[],'read':[],'errors':['http_503']}])
        events=list(r.run('Consulta documentación oficial de SQLite',initial={'tool':'search','query':'SQLite backup','url':None}))
        self.assertEqual(events[-1]['state'],'failed')
        self.assertIsNone(r.composition)

    def test_legacy_task_followup_retains_explicit_read_obligation(self):
        old=task('Read '+URL+' and explain cancellation.','conversation',{})
        old['original_request']=old['need']
        r,_,execute=make([{**ANSWER,'relation':'continue'}])
        events=list(r.run('Explica sus limitaciones.',context={'task':old,'message_id':4,'turn':1}))
        self.assertEqual(events[-1]['resolution']['reason'],'source_requirement_unmet')
        execute.assert_not_called()
        self.assertIn('source_requirement',r.task)

    def test_new_creative_task_drops_old_obligation_without_query(self):
        old=task('Lee '+URL,'read',{})
        old['source_requirement']={'kind':'read','url':URL}
        r,_,execute=make([{**ANSWER,'relation':'replace'}])
        list(r.run('Inventa un poema breve sobre el mar.',context={'task':old,'message_id':4,'turn':1}))
        self.assertEqual(r.outcome,'answer')
        self.assertNotIn('source_requirement',r.task)
        execute.assert_not_called()

    def test_successful_read_still_requires_evaluation_and_keeps_sources(self):
        r,p,_=make([judgment()],[page()])
        events=list(r.run('Lee https://www.nasa.gov/report',initial={'tool':'read','query':'NASA Artemis','url':'https://www.nasa.gov/report'},allowed_urls=['https://www.nasa.gov/report']))
        self.assertEqual(events[-1]['state'],'sources_read')
        self.assertEqual(len(r.last['used']),1)
        self.assertEqual([q.purpose for q in p.requests],['evaluate'])


class SourceObligationApiTest(unittest.TestCase):
    setUp=api.MultiuserTest.setUp
    stop=api.MultiuserTest.stop
    call=api.MultiuserTest.call
    conversation=api.MultiuserTest.conversation

    def test_failed_read_reload_followup_and_ownership(self):
        from unittest.mock import patch
        self.call('/api/admin/resolution',{'enabled':True},self.admin)
        self.call('/api/preferences',{'web_mode':'automatic'},self.alice)
        provider=Decisions([ANSWER])
        self.server.sessions.provider=provider
        self.server.sessions.tools=Mock(execute=Mock(return_value={'found':[],'read':[],'errors':['http_503']}))
        cid=self.conversation(self.alice)
        with patch.dict('os.environ',{'JARVIS_SEARCH_BACKEND':'searxng'}):
            status,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':'Lee '+URL+' y explica la cancelación.'},self.alice)
            self.assertEqual(status,200)
            self.assertEqual(events[-1]['finish_reason'],'error')
            self.assertEqual(events[-1]['code'],'source_requirement_unmet')
            self.assertEqual(len(provider.requests),1)  # Revise only; no unsupported final generation.
            saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
            self.assertEqual(saved['task_context']['source_requirement']['url'],URL)
            store=StateStore(self.directory.name)
            tools=Mock()
            reloaded=Sessions(store,Decisions([{**ANSWER,'relation':'continue'}]),tools,AuthStore(store))
            try:
                follow=list(reloaded.stream(cid,'Explica sus limitaciones.',owner=self.users['alice']))
                self.assertEqual(follow[-1]['code'],'source_requirement_unmet')
                tools.execute.assert_not_called()
            finally:reloaded.transport.close()
        for actor in (self.bob,self.admin):
            self.assertEqual(self.call('/api/conversations/'+cid,actor=actor)[0],404)
