import copy
import json
import tempfile
import time
import unittest
from unittest.mock import Mock

import test_adaptive_core as fixture
import test_multiuser as api
from jarvis.auth import AuthStore
from jarvis.core.adaptive import Resolver
from jarvis.core.sessions import Sessions
from jarvis.core.web_resolution import owned_bundle
from jarvis.state import StateStore
from jarvis.voice.segments import complete_segments
from jarvis.voice.service import spoken


def resolver(decisions, results=(), deadline=None, **limits):
    provider=fixture.Decisions(decisions)
    execute=Mock(side_effect=results)
    r=Resolver(provider,execute,Mock(),lambda:None,Mock(),
               {'steps':3,'queries':3,'inferences':3,**limits},'owned',deadline or time.monotonic()+10)
    return r,provider,execute


class WebResolutionTest(unittest.TestCase):
    def test_both_engines_fail_without_another_inference(self):
        r,p,execute=resolver([], [{'found':[],'read':[],'errors':['bing:blocked','duckduckgo:captcha']}])
        events=list(r.run('Busca documentación de Python',initial={'tool':'search','query':'Python','url':None}))
        self.assertEqual(events[-1]['resolution']['reason'],'engines_unavailable')
        self.assertEqual(len(p.requests),0)
        self.assertEqual(execute.call_count,1)

    def test_integrated_claims_bound_to_used_quotes_and_stable_voice(self):
        judge=fixture.judgment()
        source='NASA anuncia una misión Artemis. No se confirma una fecha. El año próximo no se precisa.'
        judge['quotes'][0].update(claim=source,quote=source)
        r,p,execute=resolver([judge],[fixture.page(text=source)])
        list(r.run('Busca el anuncio NASA Artemis',initial={'tool':'search','query':'NASA Artemis','url':None}))
        self.assertEqual(len(p.requests),1)
        self.assertNotIn('https://',r.reply)
        self.assertIn('[[1]]',r.reply)
        self.assertEqual(r.last['used'][0]['citation_id'],1)
        self.assertEqual(r.last['used'][0]['url'],fixture.page()['read'][0]['url'])
        stable=[]
        for end in range(1,len(r.reply)+1):
            current=complete_segments(spoken(r.reply[:end],final=False))
            self.assertEqual(current[:len(stable)],stable)
            stable=current
        audio=spoken(r.reply)
        self.assertNotIn('Sin verificar',audio)
        self.assertNotIn('[[',audio)
        self.assertIn('año',audio)
        self.assertIn('No se confirma',audio)

    def test_followup_reuse_then_expiry_and_new_topic(self):
        r,_,_=resolver([fixture.judgment()],[fixture.page()])
        list(r.run('Busca NASA Artemis',initial={'tool':'search','query':'NASA Artemis','url':None}))
        old=copy.deepcopy(r.task)
        saved_at=old['web_evidence']['saved_at']
        pdecision={'relation':'continue','goal':'general','tool':'answer','arguments':{}}
        next_,p,execute=resolver([pdecision,fixture.judgment()])
        events=list(next_.run('Explica lo leído sin consultar de nuevo',context={'task':old,'turn':1,'message_id':2}))
        self.assertEqual(events[-1]['resolution']['reason'],'reused_extracts')
        execute.assert_not_called()
        self.assertEqual([q.purpose for q in p.requests],['context','evaluate'])
        self.assertEqual(next_.task['web_evidence']['saved_at'],saved_at)  # Reuse never refreshes TTL.
        self.assertIsNone(owned_bundle(old,'news','general',saved_at+301))
        self.assertIsNone(owned_bundle(old,'thanks','conversation',saved_at+1))
        replace={'relation':'replace','goal':'conversation','tool':'answer','arguments':{}}
        new,_,execute=resolver([replace])
        list(new.run('Inventa un poema privado sobre el mar',context={'task':old,'turn':1,'message_id':3}))
        execute.assert_not_called()
        self.assertNotIn('web_evidence',new.task)

    def test_already_attempted_engine_or_urls_are_not_retried(self):
        bad={'found':[],'read':[],'errors':['duckduckgo:captcha']}
        decision={'goal':'general',**fixture.search('NASA','bing')}
        r,_,execute=resolver([decision],[bad])
        events=list(r.run('Busca NASA',initial={'tool':'search','query':'NASA','url':None}))
        self.assertEqual(execute.call_count,1)
        self.assertEqual(events[-1]['resolution']['reason'],'cycle')
        from jarvis.core.web_resolution import recovery
        result={'found':[{'url':'https://example.org/'}],'read':[],'errors':['http_503'],
                'read_attempted_urls':['https://example.org/']}
        self.assertIsNone(recovery(fixture.search(),result,set()))

    def test_budget_reserves_publication_and_does_not_extend_request(self):
        end=time.monotonic()+10
        r,_,_=resolver([fixture.judgment()],[fixture.page()],deadline=end)
        list(r.run('Busca NASA',initial={'tool':'search','query':'NASA','url':None}))
        allocation=next(e for e in r.trace if e['kind']=='budget_allocation')
        self.assertLessEqual(allocation['publication_reserve_seconds'],2)
        self.assertEqual(r.budget.request_deadline,end)
        self.assertLessEqual(r.budget.deadline,end)

    def test_failed_work_returns_publication_reserve_without_extending_deadline(self):
        end=time.monotonic()+10
        r,_,_=resolver([],deadline=end)
        def expired(action,deadline):
            r.budget.work_limit=time.monotonic()-.001
            return {'read':[],'found':[],'errors':[]}
        r.execute=expired
        events=list(r.run('Busca NASA',initial={'tool':'search','query':'NASA','url':None}))
        self.assertEqual(events[-1]['state'],'failed')
        self.assertEqual(events[-1]['resolution']['reason'],'resolution_budget')
        self.assertIsNone(r.budget.work_limit)
        self.assertEqual(r.budget.request_deadline,end)
        self.assertGreater(r.budget.remaining(),0)

    def test_equivalent_search_spaces_do_not_retry_a_previously_used_engine(self):
        decision={'goal':'general',**fixture.search('  NASA   Artemis  ','bing')}
        r,_,execute=resolver([decision],[{'read':[],'found':[],'errors':['duckduckgo:captcha']}])
        events=list(r.run('Busca NASA Artemis',initial={'tool':'search','query':'NASA Artemis','url':None}))
        self.assertEqual(execute.call_count,1)
        self.assertEqual(events[-1]['resolution']['reason'],'cycle')


class WebResolutionApiTest(unittest.TestCase):
    setUp=api.MultiuserTest.setUp
    stop=api.MultiuserTest.stop
    call=api.MultiuserTest.call
    conversation=api.MultiuserTest.conversation

    def test_private_bundle_sqlite_reload_metrics_and_other_accounts(self):
        from unittest.mock import patch
        self.call('/api/admin/resolution',{'enabled':True},self.admin)
        self.call('/api/preferences',{'web_mode':'automatic'},self.alice)
        self.server.sessions.provider=fixture.Decisions([fixture.judgment()])
        self.server.sessions.tools=Mock(execute=Mock(return_value=fixture.page()))
        cid=self.conversation(self.alice)
        with patch.dict('os.environ',{'JARVIS_SEARCH_BACKEND':'searxng'}):
            status,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':'Busca NASA Artemis'},self.alice)
            self.assertEqual(status,200)
            self.assertEqual(events[-1]['metrics']['protocol_calls'],1)
            owner=self.users['alice']
            saved=self.server.sessions.owned(owner).get(cid)
            self.assertIn('web_evidence',saved['task_context'])
            provider=fixture.Decisions([{'relation':'continue','goal':'general','tool':'answer','arguments':{}},fixture.judgment()])
            store=StateStore(self.directory.name)
            tools=Mock()
            reloaded=Sessions(store,provider,tools,AuthStore(store))
            try:
                events=list(reloaded.stream(cid,'Explica los límites de lo leído.',owner=owner))
                self.assertEqual(events[-1]['metrics']['reused_results'],1)
                self.assertEqual(events[-1]['metrics']['protocol_calls'],2)
                tools.execute.assert_not_called()
            finally:reloaded.transport.close()
        self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
        self.assertEqual(self.call('/api/conversations/'+cid,actor=self.admin)[0],404)
