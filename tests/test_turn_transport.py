from http.client import HTTPConnection
import json
import threading
import time
import unittest
from unittest.mock import patch
from uuid import uuid4
import test_multiuser as fixtures
from jarvis.models.base import ModelDelta
from jarvis.core.turn_transport import TurnChannel
from jarvis.core.turn_transport import TurnTransport
from unittest.mock import Mock
from jarvis.models.errors import ModelTimeout


class TurnTransportTest(unittest.TestCase):
    setUp = fixtures.MultiuserTest.setUp
    stop = fixtures.MultiuserTest.stop
    call = fixtures.MultiuserTest.call
    conversation = fixtures.MultiuserTest.conversation

    def test_disconnected_worker_survives_eight_seconds_and_recovers_once(self):
        cid = self.conversation(self.alice)
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        def stream(request):
            entered.set()
            while not release.wait(.02):
                if self.server.sessions.active['cancel'].is_set():
                    raise InterruptedError('cancelled')
            yield ModelDelta('Respuesta persistida sin duplicados.')
            yield ModelDelta(finish_reason='stop', prompt_tokens=10, completion_tokens=8)
        key = str(uuid4())
        body = {'message':'Una petición sintética lenta', 'submission_id':key}
        with patch.object(self.server.coordinator.provider, 'stream', stream), patch.object(self.server.coordinator.provider, 'cancel') as cancel:
            conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
            conn.request('POST','/api/conversations/'+cid+'/stream',json.dumps(body),self.alice)
            response = conn.getresponse()
            first = json.loads(response.readline()[6:]);self.assertEqual(first['type'], 'start')
            response.close();conn.close();self.assertTrue(entered.wait(2))
            for delay in (0,8.2):
                time.sleep(delay);start=time.monotonic()
                status,state,_=self.call('/api/conversations/'+cid,actor=self.alice)
                self.assertEqual(status,200);self.assertIsNotNone(state['operation'])
                self.assertLess(time.monotonic()-start,1.5, 'HTTP snapshot must not wait behind inference')
            cancel.assert_not_called()
            self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
            release.set()
            end=time.monotonic()+3
            while self.server.sessions.operation(cid,self.users['alice']) and time.monotonic()<end:time.sleep(.02)
            saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
            self.assertEqual(len(saved['messages']),2)
            self.assertEqual(saved['messages'][-1]['content'],'Respuesta persistida sin duplicados.')
            self.assertEqual(saved['messages'][-1]['finish_reason'],'stop')
            replay=self.call('/api/conversations/'+cid+'/stream',body,self.alice)[1]
            self.assertTrue(replay[-1]['replayed'])
            self.assertEqual(len(self.call('/api/conversations/'+cid,actor=self.alice)[1]['messages']),2)
            self.assertFalse(any(c.thread.is_alive() for _,c in self.server.sessions.transport.channels.values()))

    def test_private_diagnostic_validation_and_no_lost_update(self):
        cid=self.conversation(self.alice);key=str(uuid4())
        self.call('/api/conversations/'+cid+'/stream',{'message':'Hola','submission_id':key},self.alice)
        event={'phase':'stream','reason':'stream_closed','elapsed_ms':8210}
        path='/api/conversations/'+cid+'/transport'
        self.assertEqual(self.call(path,{'submission_id':key,'event':event},self.bob)[0],404)
        self.assertEqual(self.call(path,{'submission_id':key,'event':{**event,'prompt':'private'}},self.alice)[0],400)
        self.assertTrue(self.call(path,{'submission_id':key,'event':event},self.alice)[1]['recorded'])
        repo=self.server.sessions.owned(self.users['alice']);saved=repo.get(cid);run=saved['web_runs'][-1]
        repo.evidence(cid,run['request_id'],{'state':'no_query'})
        self.assertEqual(repo.get(cid)['web_runs'][-1]['evidence']['transport'],[event])

    def test_lag_is_bounded_and_never_claims_complete(self):
        channel=TurnChannel()
        for n in range(700):channel.publish({'type':'delta','text':'x'*2000})
        self.assertLessEqual(len(channel.events),256)
        self.assertLessEqual(channel.bytes,262144)
        self.assertEqual(list(channel.subscribe(lambda:None)),[{'type':'reconcile','reason':'subscriber_lag'}])

    def test_http_timeout_cleanup_then_next_turn_no_duplicate_message(self):
        cid=self.conversation(self.alice)
        provider=self.server.sessions.provider
        calls=[];released=threading.Event()
        def stream(request):
            calls.append(request.request_id)
            if len(calls)==1:
                yield ModelDelta('Parcial sintético.')
                raise ModelTimeout('controlled')
            yield ModelDelta('Siguiente turno sintético.')
            yield ModelDelta(finish_reason='stop',prompt_tokens=8,completion_tokens=4)
        with patch.object(provider,'stream',stream),patch.object(provider,'cancel',side_effect=lambda request_id:released.set()):
            _,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':'Solicitud sintética uno'},self.alice)
            terminal=[e for e in events if e['type']=='done']
            self.assertEqual(len(terminal),1)
            self.assertEqual(terminal[0]['finish_reason'],'timeout')
            self.assertEqual(events[-1]['type'],'done')
            self.assertTrue(released.is_set())
            self.assertIsNone(self.server.sessions.active)
            self.assertFalse(self.server.sessions.slot.locked())
            self.assertEqual(self.call('/ready')[0],200)
            _,second,_=self.call('/api/conversations/'+cid+'/stream',{'message':'Solicitud sintética dos'},self.alice)
            self.assertEqual(second[-1]['finish_reason'],'stop')
            self.assertEqual(len(calls),2)
            self.assertEqual(len(self.call('/api/conversations/'+cid,actor=self.alice)[1]['messages']),4)


class CleanupPublicationTest(unittest.TestCase):
    def test_cleanup_failure_is_not_a_success_or_second_terminal(self):
        sessions=Mock(active=None)
        def stream(*args):
            yield {'type':'done','finish_reason':'stop','task_status':'resolved'}
            raise ValueError('controlled cleanup')
        sessions.stream=stream
        transport=TurnTransport(sessions)
        try:
            events=list(transport.stream('c','uno',False,False,'alice',None,'one',None))
            self.assertEqual(len(events),1)
            self.assertEqual(events[0]['finish_reason'],'error')
            self.assertEqual(events[0]['code'],'cleanup_failed')
        finally:transport.close()

    def test_terminal_waits_for_cleanup_not_model_readiness_and_workers_finish(self):
        started,release,cleaned=threading.Event(),threading.Event(),threading.Event()
        sessions=Mock(active=None)
        def stream(*args):
            try:
                yield {'type':'start'}
                yield {'type':'done','finish_reason':'timeout','task_status':'error'}
            finally:
                started.set()
                release.wait(4)
                cleaned.set()
        sessions.stream=stream
        transport=TurnTransport(sessions);events=[]
        reader=threading.Thread(target=lambda:events.extend(transport.stream('c','uno',False,False,'alice',None,'one',None)))
        reader.start()
        try:
            self.assertTrue(started.wait(1))
            channel=list(transport.channels.values())[0][1]
            time.sleep(2.1)  # Cross the real subscriber heartbeat interval.
            self.assertFalse(any(e['type']=='done' for _,e in channel.events))
            self.assertFalse(channel.done)
        finally:
            release.set();reader.join(2);transport.close()
        self.assertTrue(cleaned.is_set())
        self.assertFalse(reader.is_alive())
        self.assertFalse(channel.thread.is_alive())
        self.assertEqual(events[-1]['type'],'done')
        self.assertEqual(sum(e['type']=='done' for e in events),1)
