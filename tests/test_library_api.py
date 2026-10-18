from http.client import HTTPConnection
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock
from uuid import uuid4

import test_multiuser as fixtures
from jarvis.model_library.manager import Manager
from jarvis.model_library.client import LibraryClient
from jarvis.model_library.service import Server
from test_model_library import Runtime,Network


class LibraryApiTest(unittest.TestCase):
    stop=fixtures.MultiuserTest.stop
    call=fixtures.MultiuserTest.call
    conversation=fixtures.MultiuserTest.conversation
    def setUp(self):
        fixtures.MultiuserTest.setUp(self)
        root=Path(self.directory.name);models=root/'models';models.mkdir();store=str(uuid4())
        (models/'.jarvis-model-store.json').write_text(json.dumps({'version':1,'store_id':store}))
        self.manager=Manager(models,root/'registry',store,Runtime(),Network(),mount_check=lambda p:True)
        self.addCleanup(self.manager.close)
        self.key='b'*64;self.keyfile=root/'manager.key';self.keyfile.write_text(self.key)
        self.library=Server(('127.0.0.1',0),self.manager,self.key)
        self.library_thread=threading.Thread(target=self.library.serve_forever);self.library_thread.start()
        self.addCleanup(self.stop_library)
        self.server.library=LibraryClient(self.keyfile,'127.0.0.1',self.library.server_port)
    def stop_library(self):
        self.library.shutdown();self.library_thread.join(3);self.library.server_close()
        self.assertFalse(self.library_thread.is_alive())

    def test_users_inspect_but_cannot_mutate_and_origin_csrf_unchanged(self):
        status,data,_=self.call('/api/model-library',actor=self.alice)
        self.assertEqual(status,200);self.assertEqual(data['role'],'user');self.assertEqual(data['operations'],[])
        self.assertGreaterEqual(len(data['entries']),3)
        body={'id':str(uuid4()),'action':'install','arguments':{'model':'qwen2.5-0.5b-instruct-q4_k_m'}}
        for path,value in (('/api/admin/model-library/operations',body),('/api/admin/model-library/cancel',{'id':body['id']}),
                           ('/api/models/activate',{'profile':'qwen2.5-0.5b-instruct-q4_k_m','operation_id':str(uuid4())})):
            self.assertEqual(self.call(path,value,self.alice)[0],403)
        for change in ({'Origin':'http://evil.invalid'},{'X-CSRF-Token':'invalid'}):
            self.assertEqual(self.call('/api/admin/model-library/operations',body,{**self.admin,**change})[0],403)

    def test_admin_jobs_owner_is_derived_from_session_not_client(self):
        body={'id':str(uuid4()),'action':'register','arguments':{'id':'api-added','name':'API test','repository':'Synthetic/Test',
              'revision':'c'*40,'filename':'new.gguf','estimated_memory_mib':2048}}
        status,accepted,_=self.call('/api/admin/model-library/operations',body,self.admin)
        self.assertEqual(status,202);self.assertEqual(accepted['id'],body['id'])
        self.manager.worker.join(3)
        snapshot=self.manager.registry.snapshot();op=snapshot['operations'][-1]
        self.assertEqual(op['owner'],self.server.library.owner(self.users['admin']))
        self.assertNotEqual(op['owner'],self.users['admin'])
        self.assertEqual(self.call('/api/model-library',actor=self.alice)[1]['operations'],[])
        self.assertEqual(self.call('/api/model-library',actor=self.admin)[1]['operations'][-1]['id'],body['id'])
        self.assertEqual(self.call('/api/admin/model-library/operations',{**body,'owner':self.users['bob']},self.admin)[0],400)

    def test_activation_does_not_cancel_another_users_chat(self):
        self.server.sessions.slot.acquire()
        self.addCleanup(self.server.sessions.slot.release)
        body={'id':str(uuid4()),'action':'activate','arguments':{'model':'qwen2.5-0.5b-instruct-q4_k_m'}}
        self.assertEqual(self.call('/api/admin/model-library/operations',body,self.admin)[0],429)
        self.assertEqual(self.manager.registry.snapshot()['operations'],[])

    def test_private_service_key_required_and_length_rejected_before_body(self):
        connection=HTTPConnection('127.0.0.1',self.library.server_port,timeout=3)
        connection.request('GET','/state');response=connection.getresponse();self.assertEqual(response.status,403);response.read();connection.close()
        for length,status in (('-1',400),('x',400),('99999',413)):
            connection=HTTPConnection('127.0.0.1',self.library.server_port,timeout=3)
            connection.request('POST','/operations',headers={'X-Jarvis-Key':self.key,'X-Jarvis-Owner':'a'*64,
                               'Content-Type':'application/json','Content-Length':length})
            response=connection.getresponse();self.assertEqual(response.status,status);response.read();connection.close()


if __name__=='__main__':unittest.main()
