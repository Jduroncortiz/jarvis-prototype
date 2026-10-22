from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import sys
import threading
import time
import tempfile
import subprocess
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from jarvis.tools import general
from jarvis.tools.contracts import ToolPlan
from jarvis.tools.execution import Cache, Cancellation, Engine
from jarvis.tools.extract import extract
from jarvis.tools.passages import select_passages, rank_candidates
from jarvis.tools.search_options import options, EngineHealth, LANGUAGES, RANGES
from jarvis.tools.web import RequestBudget, WebError
import test_general_search as fixtures


class SearchEfficiencyTest(unittest.TestCase):
    def test_language_response_independent_real_http_and_validated_broker(self):
        fixture = fixtures.GeneralSearchTest()
        self.addCleanup(fixture.doCleanups)
        server, dns, wire = fixture.server()
        with dns, wire:
            general.SearXNG().search('Python cancellation documentation', time.monotonic()+2,
                                     search_language='en', time_range='year')
        form = parse_qs(server.last_body.decode())
        self.assertEqual(form['language'], ['en'])
        self.assertEqual(form['time_range'], ['year'])
        self.assertEqual(form['safesearch'], ['0'])
        self.assertEqual(options('Python cancellation documentation')['search_language'], 'en')
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'deploy'))
        self.addCleanup(lambda:sys.path.remove(str(Path(__file__).resolve().parents[1]/'deploy')))
        from searxng_broker import search_parameters
        self.assertEqual(set(LANGUAGES), {v for v in LANGUAGES if search_parameters(v,'any')})
        self.assertEqual(set(RANGES), {v for v in RANGES if search_parameters('all',v)})
        for args in ({'search_language':'https://evil.example'}, {'time_range':'week'}, {'engine':'arbitrary'}):
            with self.assertRaises(ValueError):
                ToolPlan('search', {'query':'test','url':None,**args}).document()
        with self.assertRaises(ValueError):
            search_parameters('arbitrary', 'day')

    def test_alternates_two_workers_shared_budget_deadline_and_cleanup(self):
        found = [{'url':f'https://host{i}.example/page','title':'Cancellation'} for i in range(5)]
        lock, active, peak, calls = threading.Lock(), 0, 0, []
        def fetch(url):
            nonlocal active, peak
            with lock:
                active += 1; peak = max(peak,active); calls.append(url)
            try:
                time.sleep(.03)
                if url in (found[0]['url'],found[1]['url']):
                    raise WebError('http_503')
                return {'url':url,'media':'text/plain','text':'Cancellation '+url+' does not stop running work.'}
            finally:
                with lock:active -= 1
        with patch.object(general.SearXNG,'search',return_value={'found':found,'errors':[]}), patch.object(general.Fetcher,'fetch',side_effect=fetch):
            result = general.general_lookup('Cancellation',None,time.monotonic()+1)
        self.assertEqual(len(result['read']), 2)
        self.assertEqual(len(calls), 4)
        self.assertEqual(peak, 2)
        self.assertEqual(active, 0)
        self.assertFalse(any(t.name.startswith('jarvis-reader') for t in threading.enumerate()))
        budget = RequestBudget(6)
        def take(_):
            try:budget.take();return True
            except WebError:return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(take,range(40))),6)

    def test_cancel_workers_join_and_no_new_candidate(self):
        cancel, entered = Cancellation(), threading.Event()
        found = [{'url':f'https://host{i}.example/','title':'test'} for i in range(5)]
        def fetch(url):
            entered.set()
            while not cancel.event.wait(.01):
                pass
            cancel.check()
        errors = []
        def run():
            try:general.general_lookup('test',None,time.monotonic()+1,cancel)
            except WebError as e:errors.append(str(e))
        with patch.object(general.SearXNG,'search',return_value={'found':found,'errors':[]}), patch.object(general.Fetcher,'fetch',side_effect=fetch) as f:
            worker = threading.Thread(target=run)
            worker.start();self.assertTrue(entered.wait(1));cancel.cancel();worker.join(1)
            self.assertFalse(worker.is_alive())
            self.assertLessEqual(f.call_count,2)
        self.assertEqual(errors,['tool_cancelled'])
        self.assertFalse(any(t.name.startswith('jarvis-reader') for t in threading.enumerate()))

    def test_tail_passage_and_dates_are_not_fabricated(self):
        text = 'Unrelated introduction. '*700+'Cancellation cannot stop running tasks. Año, mañana, no: 7 °C.'
        selected = select_passages(text,'Cancellation running tasks')
        self.assertIn('cannot stop running tasks',selected['text'])
        self.assertIn('Año',selected['text'])
        self.assertLessEqual(len(selected['text']),4800)
        html = '<html><title>Cancel</title><meta property="article:published_time" content="2010-01-01"><meta property="article:modified_time" content="2025-01-01"><article><p>'+text+'</p></article></html>'
        page = extract(html,'Cancellation running tasks')
        self.assertIn('cannot stop running tasks',page['text'])
        self.assertEqual(page['published_at'],'2010-01-01')
        self.assertEqual(page['updated_at'],'2025-01-01')
        self.assertIsNone(extract('<article><p>Undated source.</p></article>')['date'])

    def test_health_cooldown_no_query_or_evidence_and_owner_cache_options(self):
        now=[0];health=EngineHealth(lambda:now[0]);cache=Cache()
        calls=[]
        def search(query,deadline,cancel,engine,**opts):
            calls.append((query,engine,opts))
            return {'found':[],'errors':['duckduckgo:captcha','bing:blocked']}
        with patch.object(general.SearXNG,'search',side_effect=search):
            for owner in ('alice','bob'):
                general.general_lookup('private',None,time.monotonic()+1,cache=cache,partition=owner,health=health)
        self.assertEqual(len(calls),1)
        self.assertNotIn('private',str(health.until))
        now[0]=61
        self.assertEqual(len(health.available('both')),2)
        found=[{'url':'https://example.org/','title':'test'}]
        with patch.object(general.SearXNG,'search',return_value={'found':found,'errors':[]}) as search, patch.object(general.Fetcher,'fetch',return_value={'url':found[0]['url'],'media':'text/plain','text':'test'}):
            for owner,lang,engine,range_ in [('alice','en','both','any'),('alice','en','both','any'),('bob','en','both','any'),('alice','nl','both','any'),('alice','en','bing','any'),('alice','en','both','day')]:
                general.general_lookup('test',None,time.monotonic()+1,cache=cache,partition=owner,search_language=lang,engine=engine,time_range=range_)
        self.assertEqual(search.call_count,5)

    def test_domain_extension_is_not_primary_proof(self):
        found=[{'url':'https://unrelated.gov/','title':'Nothing useful'}, {'url':'https://project.org/','title':'Official Python cancellation limits'}]
        self.assertEqual(rank_candidates(found,'Python cancellation')[0]['url'],found[1]['url'])

    def test_old_reference_undated_current_and_consultation_are_distinct(self):
        from jarvis.tools.freshness import policy, accepts
        from datetime import date
        old = {'date':'2010-01-01', 'fetched_at':'2026-10-22'}
        self.assertTrue(accepts(old, policy('TLS documentation','general')))
        self.assertFalse(accepts(old, policy('today news','current'),date(2026,10,22)))
        self.assertFalse(accepts({'fetched_at':'2026-10-22'},policy('latest news','current'),date(2026,10,22)))
        self.assertTrue(accepts({'date':'2010-01-01','updated_at':'2026-10-22'},policy('today news','current'),date(2026,10,22)))

    def test_two_real_slow_reads_share_deadline_and_leave_no_resources(self):
        import test_web_deadline as fixtures
        found=[{'url':'http://example.test/slow-headers','title':'test'},
               {'url':'http://example.test/slow-body','title':'test'}]
        with fixtures.transport() as net, patch.object(general.SearXNG,'search',return_value={'found':found,'errors':[]}):
            start=time.monotonic()
            result=general.general_lookup('test',None,start+fixtures.BUDGET,Cancellation())
            self.assertLessEqual(time.monotonic()-start,fixtures.BUDGET+fixtures.TOLERANCE)
            self.assertEqual(result['read'],[])
            self.assertTrue(all(g.closed and not g.timer.is_alive() for g in net.guards))
            self.assertTrue(all(s.fileno()==-1 for s in net.sockets))
        self.assertFalse(any(t.name.startswith('jarvis-reader') for t in threading.enumerate()))

    def test_broker_and_real_child_preserve_language_range_and_engine_timing(self):
        import os
        from urllib.parse import urlencode
        root=Path(__file__).resolve().parents[1]
        sys.path.insert(0,str(root/'deploy'))
        self.addCleanup(lambda:sys.path.remove(str(root/'deploy')))
        import searxng_broker as broker
        # Only the upstream search application is controlled. Broker, child
        # process, form validation, transport and cleanup are real.
        with tempfile.TemporaryDirectory() as directory:
            Path(directory,'searxng_app.py').write_text('''import json
class Response:
    status_code=200
    is_json=True
    headers={'Server-Timing':'total_0_bing;dur=125.5'}
    def __init__(self,data):self.data=data
    def get_data(self):return json.dumps({'results':[], 'fixture_parameters':self.data}).encode()
class Client:
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def post(self,path,data):return Response(data)
class App:
    def test_client(self):return Client()
search_app=App()
''',encoding='utf-8')
            original=subprocess.Popen
            children=[]
            def launch(command,**kwargs):
                env=dict(os.environ,PYTHONPATH=directory+os.pathsep+str(root/'deploy'))
                code='import runpy;runpy.run_path('+repr(str(root/'deploy/searxng_job.py'))+',run_name="__main__")'
                child=original([sys.executable,'-c',code],env=env,**kwargs)
                children.append(child)
                return child
            server=ThreadingHTTPServer(('127.0.0.1',0),broker.Handler)
            server.slot=threading.Lock()
            thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02});thread.start()
            try:
                with patch.object(broker.subprocess,'Popen',side_effect=launch):
                    conn=HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                    try:
                        conn.request('POST','/search',urlencode({'q':'cancellation documentation','format':'json','language':'nl-BE',
                            'time_range':'year','categories':'general','engines':'bing','safesearch':'0','pageno':'1'}),
                            {'Content-Type':'application/x-www-form-urlencoded'})
                        response=conn.getresponse();self.assertEqual(response.status,200);data=json.load(response)
                    finally:conn.close()
                self.assertEqual(data['fixture_parameters']['language'],'nl-BE')
                self.assertEqual(data['fixture_parameters']['time_range'],'year')
                self.assertEqual(data['fixture_parameters']['safesearch'],'0')
                self.assertEqual(data['jarvis_engine_seconds'],{'bing':.1255})
                self.assertTrue(all(c.poll() is not None for c in children))
                self.assertFalse(server.slot.locked())
            finally:
                server.shutdown();server.server_close();thread.join(1)
