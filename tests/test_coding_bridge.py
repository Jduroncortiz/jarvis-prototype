import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jarvis.coding.bridge import Bridge
from jarvis.coding.policy import TaskError
from jarvis.coding.telegram import Receiver, dispatch, summary
import test_coding_tasks as fixtures
from test_coding_tasks import request


def update(text,ident=1,sender=123):
    return {'update_id':ident,'message':{'from':{'id':sender,'is_bot':False},'chat':{'id':sender,'type':'private'},'text':text}}


class BridgeTest(unittest.TestCase):
    # Reuse fixture, not inherited task tests.
    def setUp(self):
        fixtures.CodingTasksTest.setUp(self);self.bridge=Bridge(self.service)
    submit=fixtures.CodingTasksTest.submit
    step=fixtures.CodingTasksTest.step
    def run_bridge(self,action,data,sender=123):return self.bridge.run({'sender_id':sender,'chat_id':sender,'action':action,'data':data})
    def pair(self,sender=123,owner=None):
        code=self.bridge.issue(owner or self.users['admin'])['code'];return self.run_bridge('pair',{'code':code},sender)
    def test_pair_expiry_single_use_and_revocation(self):
        code=self.bridge.issue(self.users['admin'])['code'];self.now+=301
        with self.assertRaises(TaskError):self.run_bridge('pair',{'code':code})
        self.pair();self.assertEqual(self.run_bridge('list',{})['tasks'],[])
        self.bridge.unpair(self.users['admin'])
        with self.assertRaises(TaskError):self.run_bridge('list',{})
    def test_web_telegram_same_owner_source_and_cross_account(self):
        self.pair();task=self.run_bridge('submit',request())
        self.assertEqual(task['source'],'telegram')
        self.assertEqual(self.service.get(self.users['admin'],task['id'])['id'],task['id'])
        self.pair(456,self.users['otheradmin'])
        with self.assertRaises(TaskError):self.run_bridge('get',{'id':task['id']},456)
        with self.assertRaises(TaskError):self.run_bridge('cancel',{'id':task['id']},456)
        self.assertEqual(self.run_bridge('list',{},456)['tasks'],[])
    def test_notification_failure_does_not_change_success(self):
        self.pair();client=self
        class Client:
            def call(_,sender,chat,action,data):return client.run_bridge(action,data,sender)
        class Bot:
            fail=True
            def send(self,chat,text):
                if self.fail:raise OSError('controlled delivery failure')
        bot=Bot();receiver=Receiver(str(Path(self.temp.name)/'inbox.db'),Client(),bot)
        receiver.accept(update('/code demo local Make a synthetic change.'))
        receiver.accept(update('/code demo local Make a synthetic change.'))
        task=self.service.list(self.users['admin'])[0];self.step();self.provider.status='finished';self.step()
        with self.assertRaises(OSError):receiver.deliver()
        self.assertEqual(self.service.get(task['owner'],task['id'])['state'],'completed')
        self.assertEqual(len(self.service.list(task['owner'])),1)
        receiver=Receiver(str(Path(self.temp.name)/'inbox.db'),Client(),bot)
        self.assertEqual(receiver.offset,2);bot.fail=False;receiver.deliver()
        self.assertEqual(self.run_bridge('notifications',{})['notifications'],[])
    def test_sender_not_chat_alone_and_normal_user(self):
        self.pair()
        for data in [update('/tasks'),update('/tasks')]:
            data['message']['from']['id']=999
            with self.assertRaises(TaskError):dispatch(data,object())
        with self.assertRaises(TaskError):self.bridge.issue(self.users['alice'])
        with self.assertRaises(TaskError):self.bridge.run({'sender_id':123,'chat_id':456,'action':'list','data':{}})
    def test_unknown_states_not_success(self):
        task=self.submit()
        for state in ['unknown','failed','disconnected','cancel_pending']:
            self.assertNotIn('✓',summary({**task,'state':state}))


class BridgeHttpTest(unittest.TestCase):
    setUp=fixtures.CodingHttpTest.setUp
    close=fixtures.CodingHttpTest.close
    call=fixtures.CodingHttpTest.call
    def test_http_bridge_secret_not_cookie_and_web_pair_csrf(self):
        key=Path(self.temp.name)/'bridge-key';key.write_text('x'*43)
        with patch.dict('os.environ',{'JARVIS_CODING_BRIDGE_KEY_FILE':str(key)}):
            status,pair=self.call('/api/coding/pair',{});self.assertEqual(status,200)
            body={'sender_id':123,'chat_id':123,'action':'pair','data':{'code':pair['code']}}
            self.assertEqual(self.call('/api/coding/bridge',body)[0],401)
            trusted={'Authorization':'Bearer '+'x'*43,'Content-Type':'application/json'}
            self.assertEqual(self.call('/api/coding/bridge',body,trusted)[0],200)
            status,task=self.call('/api/coding/bridge',{**body,'action':'submit','data':request()},trusted)
            self.assertEqual(status,200);self.assertEqual(task['source'],'telegram')
            self.assertEqual(self.call('/api/coding/tasks/'+task['id'])[1]['id'],task['id'])
            self.assertEqual(self.call('/api/coding/pair',{},self.alice)[0],403)
            self.assertEqual(self.call('/api/coding/pair',{}, {**self.admin,'X-CSRF-Token':'invalid'})[0],403)
    def test_tasks_page_admin_and_preserved_navigation(self):
        from http.client import HTTPConnection
        for actor,expected in [(self.admin,200),(self.alice,403)]:
            c=HTTPConnection(*self.server.server_address);c.request('GET','/tasks',headers=actor);r=c.getresponse();raw=r.read();c.close()
            self.assertEqual(r.status,expected)
            if expected==200:self.assertIn(b'coding-tasks.js',raw)
