from http.client import HTTPConnection
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import test_multiuser as fixtures
from jarvis.model_library.manager import Manager, LibraryError
from jarvis.model_library.client import LibraryClient
from jarvis.model_library.service import Server
from test_model_library import Runtime,Network
from jarvis.tools.general import fixed_addresses, InternalConnection
from jarvis.tools.web import NetworkDeadline, WebError
import time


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

    def test_service_name_real_http_state_create_cancel_and_authentication(self):
        client=LibraryClient(self.keyfile,port=self.library.server_port)
        self.assertEqual(client.host,'model-manager')
        self.server.library=client
        # Only DNS is substituted. RPC, InternalConnection, sockets, HTTP service,
        # service credentials and web session/Origin/CSRF remain real.
        with patch('jarvis.model_library.client.fixed_addresses',return_value=['127.0.0.1']) as dns:
            status,state,_=self.call('/api/model-library',actor=self.admin)
            self.assertEqual(status,200,state)
            self.assertGreaterEqual(len(state['entries']),3)
            values={'id':'named-service-model','name':'Named service test','repository':'Synthetic/Test',
                    'revision':'c'*40,'filename':'named.gguf','estimated_memory_mib':2048}
            body={'id':str(uuid4()),'action':'register','arguments':values}
            self.assertEqual(self.call('/api/admin/model-library/operations',body,self.admin)[0],202)
            self.manager.worker.join(3);self.assertFalse(self.manager.worker.is_alive())
            self.assertEqual(client.state(self.users['admin'])['operations'][-1]['stage'],'complete')
            self.manager.network.slow=True
            body={'id':str(uuid4()),'action':'install','arguments':{'model':values['id']}}
            self.assertEqual(self.call('/api/admin/model-library/operations',body,self.admin)[0],202)
            self.assertTrue(self.manager.network.started.wait(2))
            with self.assertRaises(LibraryError) as error:client.cancel(self.users['alice'],body['id'])
            self.assertEqual(error.exception.status,403)
            status,result,_=self.call('/api/admin/model-library/cancel',{'id':body['id']},self.admin)
            self.assertEqual(status,200,result);self.assertTrue(result['cancelled'])
            self.manager.worker.join(3);self.assertFalse(self.manager.worker.is_alive())
            state=client.state(self.users['admin'])
            self.assertEqual(state['operations'][-1]['stage'],'cancelled')
            self.assertEqual(client.state(self.users['alice'])['operations'],[])
            self.assertEqual(list(self.manager.partials.iterdir()),[])
            bad_key=Path(self.directory.name)/'wrong-service-key';bad_key.write_text('f'*64)
            with self.assertRaises(LibraryError) as error:
                LibraryClient(bad_key,port=self.library.server_port).state(self.users['admin'])
            self.assertEqual(error.exception.status,403)
            for call in dns.call_args_list:self.assertEqual(call.args[2],'model-manager')

    def test_unauthorized_internal_destinations_rejected_before_dns_or_connect(self):
        for host in ('evil.invalid','model-manager.evil.invalid','MODEL-MANAGER','model-manager.',
                     'http://model-manager','localhost','169.254.169.254'):
            with self.subTest(host=host),patch('jarvis.tools.general.subprocess.Popen') as dns:
                with self.assertRaisesRegex(ValueError,'library_internal_endpoint'):
                    LibraryClient(self.keyfile,host,self.library.server_port)
                with self.assertRaisesRegex(WebError,'invalid_internal_service'):
                    fixed_addresses(time.monotonic()+3,None,host)
                dns.assert_not_called()
                guard=NetworkDeadline(time.monotonic()+3)
                try:
                    with patch('jarvis.tools.general.socket.socket') as socket:
                        with self.assertRaisesRegex(WebError,'invalid_internal_service'):
                            InternalConnection('127.0.0.1',guard,host,self.library.server_port)
                        socket.assert_not_called()
                finally:guard.close()


if __name__=='__main__':unittest.main()
