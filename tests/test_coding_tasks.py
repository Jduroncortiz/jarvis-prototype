from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from uuid import uuid4

from auth_helpers import bootstrap, PASSWORD, headers
from jarvis.coding.policy import Policy, TaskError
from jarvis.coding.service import TaskService
from jarvis.coding.openhands import OpenHands
from jarvis.config import Settings
from jarvis.interfaces.http import make_server


def policy():
    return Policy({'version':1,'budget_eur':0,'sandbox_guard_verified':True,'egress_local_only_verified':True,
        'poll_seconds':2,'repositories':{'demo':{'repository':'fixture/demo','base_branch':'main','base_sha':'a'*40}},
        'profiles':{'local':{'billing':'local-only','model':'local/demo','base_url':'http://127.0.0.1:9000'}}})


def request(key='synthetic-task-key-01'):
    return {'repository':'demo','profile':'local','instruction':'Add an isolated synthetic test.','idempotency_key':key}


class Provider:
    def __init__(self):
        self.posts=0;self.pauses=0;self.status='running';self.sandbox='RUNNING';self.lost=False;self.quota=False
    def preflight(self,profile):
        if self.quota:raise TaskError('provider_quota_exhausted',503)
        return {'model':profile['model']}
    def create(self,task):
        self.posts+=1;self.task=task.copy()
        if self.lost:raise TaskError('provider_disconnected',503)
        return {'id':str(uuid4())}
    def start(self,identifier):return {'status':'READY','app_conversation_id':self.task['conversation_id']}
    def conversation(self,identifier):return {'id':identifier,'selected_repository':'fixture/demo','sandbox_id':'sandbox-1','sandbox_status':self.sandbox,'execution_status':self.status,'pr_number':[1]}
    def events(self,identifier,cursor):return {'items':[{'id':'event-1','message':'Tests pass!'}],'next_page_id':None}
    def cancel(self,task,conversation):self.pauses+=1


class CodingTasksTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.auth=bootstrap(self.temp.name)
        self.auth.create_user('alice',PASSWORD)
        self.auth.create_user('otheradmin',PASSWORD,role='admin')
        self.users={x['username']:x['id'] for x in self.auth.users()}
        self.now=1000;self.provider=Provider()
        self.service=TaskService(self.temp.name,self.auth,policy(),self.provider,lambda:self.now)
    def submit(self):return self.service.submit(self.users['admin'],request())
    def step(self):self.now+=65;self.service.tick()
    def test_owner_admin_alias_branches_and_duplicate(self):
        task=self.submit()
        self.assertEqual(task['base_branch'],'main');self.assertNotEqual(task['task_branch'],'main')
        self.assertEqual(task['id'],self.submit()['id'])
        for key,value in [('base_branch','other'),('repository','/tmp/evil'),('repository','unconfigured')]:
            with self.subTest(key=key,value=value),self.assertRaises(TaskError):self.service.submit(self.users['admin'],{**request(),key:value})
        with self.assertRaises(TaskError):self.service.submit(self.users['alice'],request())
        with self.assertRaises(TaskError):self.service.get(self.users['otheradmin'],task['id'])
        self.assertEqual(self.service.list(self.users['otheradmin']),[])
        self.step();self.step();self.assertEqual(self.provider.posts,1)
    def test_lost_creation_and_restart_never_repost(self):
        task=self.submit();self.provider.lost=True;self.step()
        self.assertEqual(self.service.get(task['owner'],task['id'])['state'],'unknown')
        self.service=TaskService(self.temp.name,self.auth,policy(),self.provider,lambda:self.now)
        self.step();self.assertEqual(self.provider.posts,1)
        self.assertEqual(self.service.get(task['owner'],task['id'])['state'],'running')
    def test_crash_after_commit_before_response(self):
        task=self.submit()
        with self.service.db() as db:
            task['state']='creating';db.execute('UPDATE tasks SET value=?,lease_until=?',(json.dumps(task),self.now+60))
        self.provider.task=task
        restarted=TaskService(self.temp.name,self.auth,policy(),self.provider,lambda:self.now)
        self.now+=61;restarted.tick()
        self.assertEqual(self.provider.posts,0)
        self.assertEqual(restarted.get(task['owner'],task['id'])['state'],'running')
    def test_paused_null_and_agent_prose_are_not_success(self):
        task=self.submit();self.step();self.provider.status=None;self.provider.sandbox='PAUSED';self.step()
        value=self.service.get(task['owner'],task['id'])
        self.assertEqual(value['state'],'paused');self.assertFalse(value['execution_finished'])
        self.assertEqual(value['tests']['status'],'unavailable');self.assertFalse(value['review_ready'])
    def test_cancel_startup_and_confirmed_pause(self):
        task=self.submit();self.step();self.service.cancel(task['owner'],task['id']);self.step()
        self.assertEqual(self.service.get(task['owner'],task['id'])['state'],'cancel_pending')
        self.assertEqual(self.provider.pauses,1)
        self.provider.sandbox='PAUSED';self.provider.status=None;self.step()
        self.assertEqual(self.service.get(task['owner'],task['id'])['state'],'cancelled')
    def test_queued_cancel_never_creates(self):
        task=self.submit();self.service.cancel(task['owner'],task['id']);self.step();self.assertEqual(self.provider.posts,0)
    def test_monitor_disconnection_does_not_claim_execution_stopped(self):
        task=self.submit();self.step()
        self.provider.conversation=lambda _: (_ for _ in ()).throw(TaskError('provider_disconnected',503))
        self.step();value=self.service.get(task['owner'],task['id'])
        self.assertEqual(value['state'],'disconnected');self.assertFalse(value['execution_finished'])
    def test_free_exhaustion_no_fallback_no_post(self):
        task=self.submit();self.provider.quota=True;self.step();self.step()
        self.assertEqual(self.provider.posts,0)
        self.assertFalse(self.service.get(task['owner'],task['id'])['execution_finished'])
    def test_completed_history_does_not_starve_new_work(self):
        task=self.submit()
        with self.service.db() as db:
            task['state']='completed'
            for index in range(101):
                other={**task,'id':'finished-'+str(index)}
                db.execute('INSERT INTO tasks(id,owner,key,fingerprint,value,next_poll) VALUES(?,?,?,?,?,0)',
                           (other['id'],task['owner'],'old-'+str(index),'old',json.dumps(other)))
        self.step();self.assertEqual(self.provider.posts,1)


class CodingHttpTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        auth=bootstrap(self.temp.name);auth.create_user('alice',PASSWORD);auth.create_user('otheradmin',PASSWORD,role='admin')
        self.server=make_server(Settings('127.0.0.1',0,'fake-test','test','ERROR',state_dir=self.temp.name))
        self.server.coding=TaskService(self.temp.name,self.server.auth,policy(),Provider())
        self.thread=threading.Thread(target=self.server.serve_forever);self.thread.start();self.addCleanup(self.close)
        self.admin=headers(self.server);self.alice=headers(self.server,'alice');self.other=headers(self.server,'otheradmin')
    def close(self):self.server.shutdown();self.thread.join();self.server.server_close()
    def call(self,path,body=None,actor=None):
        c=HTTPConnection(*self.server.server_address,timeout=5)
        c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),actor or self.admin)
        r=c.getresponse();raw=r.read();c.close();return r.status,json.loads(raw)
    def test_authenticated_api_real_csrf_and_isolation(self):
        status,task=self.call('/api/coding/tasks',request());self.assertEqual(status,202)
        self.assertEqual(self.call('/api/coding/tasks',request())[1]['id'],task['id'])
        self.assertEqual(self.call('/api/coding/tasks',request(),self.alice)[0],403)
        self.assertEqual(self.call('/api/coding/tasks/'+task['id'],actor=self.other)[0],404)
        self.assertEqual(self.call('/api/coding/tasks/'+task['id']+'/cancel',{},self.other)[0],404)
        self.assertEqual(self.call('/api/coding/tasks',request(),{**self.admin,'X-CSRF-Token':'bad'})[0],403)
        self.assertEqual(self.call('/api/coding/tasks',request(),{**self.admin,'Origin':'http://evil.test'})[0],403)
        self.assertEqual(self.call('/api/coding/tasks/'+task['id'])[1]['id'],task['id'])


class AdapterHttpTest(unittest.TestCase):
    def test_actual_http_auth_pinned_paths_and_shared_sandbox_refusal(self):
        calls=[];cid=str(uuid4());start=str(uuid4())
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):self.reply()
            def do_POST(self):self.reply()
            def reply(self):
                calls.append((self.command,self.path,self.headers.get('Authorization')))
                n=int(self.headers.get('Content-Length','0'));raw=self.rfile.read(n)
                if self.headers.get('Authorization')!='Bearer fixture-secret':self.send_error(401);return
                if self.path=='/api/v1/settings':value={'sandbox_grouping_strategy':'NO_GROUPING','agent_settings':{'llm':{'model':'local/demo','base_url':'http://127.0.0.1:9000'}}}
                elif self.command=='POST' and self.path=='/api/v1/app-conversations':
                    body=json.loads(raw);assert body['conversation_id']==cid;assert body['selected_branch']=='main';assert body['public'] is False;value={'id':start}
                elif 'start-tasks?' in self.path:value=[{'id':start,'status':'READY','app_conversation_id':cid}]
                elif '/search?' in self.path and 'app-conversations' in self.path:value={'items':[{'id':cid},{'id':str(uuid4())}],'next_page_id':None}
                elif '/events/search?' in self.path:value={'items':[],'next_page_id':None}
                else:value=[{'id':cid,'selected_repository':'fixture/demo'}]
                body=json.dumps(value).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        with tempfile.TemporaryDirectory() as directory:
            key=Path(directory)/'key';key.write_text('fixture-secret')
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever);thread.start()
            try:
                adapter=OpenHands('http://127.0.0.1:'+str(server.server_port),key)
                adapter.preflight(policy().profiles['local'])
                task={'id':str(uuid4()),'conversation_id':cid,'repository':'fixture/demo','base_branch':'main','task_branch':'jarvis/task-fixture','instruction':'Synthetic test'}
                self.assertEqual(adapter.create(task)['id'],start)
                self.assertEqual(adapter.start(start)['app_conversation_id'],cid)
                adapter.conversation(cid);adapter.events(cid,None)
                with self.assertRaisesRegex(TaskError,'shared_sandbox'):adapter.cancel(task,{'sandbox_id':'shared'})
                self.assertFalse(any('/pause' in c[1] for c in calls))
                self.assertTrue(all(c[2]=='Bearer fixture-secret' for c in calls))
            finally:server.shutdown();thread.join();server.server_close()
        with self.assertRaises(TaskError):OpenHands('http://untrusted.example:3000','unused')
