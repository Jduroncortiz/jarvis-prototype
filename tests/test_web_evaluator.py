import copy
import importlib.util
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import os
import shutil
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from auth_helpers import bootstrap, PASSWORD
from jarvis.config import Settings
from jarvis.interfaces.http import make_server
from jarvis.interfaces.account_http import AccountRequestHandler
from jarvis.models.base import ModelDelta
from jarvis.models.fake import FakeDeterministicProvider

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('web_evaluator',ROOT/'scripts/evaluate_web_http.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
CORPUS = ROOT/'evaluation/web-corpus.json'
CERT, KEY = (ROOT/'tests/fixtures'/n for n in ('web-deadline-cert.pem','web-deadline-key.pem'))


class ControlledProvider(FakeDeterministicProvider):
    def stream(self, request):
        time.sleep(.06)
        yield ModelDelta('Respuesta sintética, no dato real. ')
        time.sleep(.06)
        yield ModelDelta(finish_reason='stop',prompt_tokens=8,completion_tokens=6)


class Handler(AccountRequestHandler):
    def do_GET(self):
        if self.path == '/ready' and self.server.not_ready:
            self.server.not_ready -= 1
            self._send_json({'status':'recovering'},503)
            return
        history = self.path.startswith('/api/conversations/') and self.path.count('/') == 3
        if history:
            time.sleep(.09)
            if self.server.history_error:
                self.server.history_error=False
                self._session()
                self._send_json({'error':'controlled'},503)
                return
        super().do_GET()

    def do_POST(self):
        kind = ('options' if self.path.endswith('/options') else 'stream' if self.path.endswith('/stream') else self.path)
        self.server.audit.append({'kind':kind,'cookie':bool(self.headers.get('Cookie')),'csrf':bool(self.headers.get('X-CSRF-Token')),
                                  'origin':self.headers.get('Origin') == self.server.public_origin})
        if kind == 'options' and self.server.config_error:
            self.server.config_error-=1
        if kind == 'options' and self.server.config_error == 0:
            self.server.config_error=None
            self._session(mutation=True); self._read_json()
            self._send_json({'error':'controlled configuration'},400)
            return
        if kind == '/api/logout' and self.server.logout_error:
            self._session(mutation=True); self._read_json()
            self._send_json({'error':'controlled logout'},503)
            return
        if kind == 'stream':
            time.sleep(.08)
            if self.server.sse_events is not None:
                self._session(mutation=True); self._read_json()
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream')
                data=b''.join(b'data: '+json.dumps(e).encode()+b'\n\n' for e in self.server.sse_events)
                self.send_header('Content-Length',str(len(data)))
                self.end_headers();self.wfile.write(data)
                return
            if self.server.transport_error:
                self.server.transport_error=False
                self._session(mutation=True); self._read_json()
                self.close_connection=True
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream')
                self.send_header('Transfer-Encoding','chunked')
                self.end_headers()
                chunk=b'data: {"type":"start"}\n\ndata: {"type":"delta","text":"partial"}\n\n'
                self.wfile.write(('%x\r\n'%len(chunk)).encode()+chunk+b'\r\nff\r\nshort')
                self.wfile.flush()
                self.connection.shutdown(socket.SHUT_RDWR)
                return
        super().do_POST()


class WebEvaluatorTest(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        bootstrap(self.directory.name)
        self.server=make_server(Settings('127.0.0.1',0,'fake-test','test','ERROR',state_dir=self.directory.name))
        self.server.public_origin=f'https://example.test:{self.server.server_port}'
        self.server.RequestHandlerClass=Handler
        self.server.config_error=None
        self.server.not_ready=0
        self.server.sse_events=None
        self.server.history_error=self.server.logout_error=self.server.transport_error=False
        self.server.audit=[]
        self.server.sessions.provider=ControlledProvider()
        self.server.sessions.tools=Mock(query=Mock(return_value={'read':[],'found':[],'errors':['controlled_no_sources']}),
                                        execute=Mock(return_value={'read':[],'found':[],'errors':['controlled_no_sources'],'state':'failed','reply':'Datos controlados no disponibles.'}))
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(CERT,KEY)
        self.server.socket=ctx.wrap_socket(self.server.socket,server_side=True)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01})
        self.thread.start()
        self.addCleanup(self.stop)
        original=socket.getaddrinfo
        def resolve(host,*args,**kwargs):
            return original('127.0.0.1' if host == 'example.test' else host,*args,**kwargs)
        dns=patch.object(socket,'getaddrinfo',side_effect=resolve);dns.start();self.addCleanup(dns.stop)

    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join(2)
        self.assertFalse(self.thread.is_alive())

    def run_corpus(self, corpus=CORPUS, isolated_cli=False):
        output=Path(self.directory.name)/'result.json'
        arguments=['--url',self.server.public_origin,'--ca',str(CERT),'--output',str(output),
                   '--deployed-sha','controlled-not-i7','--profile','controlled-not-gguf']
        if isolated_cli:
            bundle=Path(self.directory.name)/'bundle'
            (bundle/'scripts').mkdir(parents=True);(bundle/'evaluation').mkdir()
            script=bundle/'scripts/evaluate_web_http.py'
            shutil.copy2(ROOT/'scripts/evaluate_web_http.py',script)
            shutil.copy2(corpus,bundle/'evaluation/web-corpus.json')
            # Only DNS is mapped in the subprocess; TLS/auth/API/CLI are real.
            bootstrap_code=('import runpy,socket,sys,getpass;r=socket.getaddrinfo;'
                'socket.getaddrinfo=lambda host,*a,**k:r("127.0.0.1" if host=="example.test" else host,*a,**k);'
                'getpass.getpass=lambda:input();'
                'sys.argv='+repr([str(script),*arguments])+';runpy.run_path('+repr(str(script))+',run_name="__main__")')
            env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'}
            result=subprocess.run([sys.executable,'-c',bootstrap_code],cwd=bundle,env=env,
                input='admin\n'+PASSWORD+'\n',text=True,capture_output=True,timeout=60)
            self.assertIn(result.returncode,(0,1),result.stderr)
            self.assertNotIn(PASSWORD,result.stdout+result.stderr)
            code=result.returncode
        else:
            with patch('builtins.input',return_value='admin'),patch.object(runner.getpass,'getpass',return_value=PASSWORD),patch('sys.stdout',io.StringIO()):
                code=runner.main([*arguments,'--corpus',str(corpus)])
        return code,json.loads(output.read_text(encoding='utf-8'))

    def test_original_off_is_400_and_corrected_runner_reaches_twenty(self):
        client=runner.Client(self.server.public_origin,str(CERT))
        actor=client.call('/api/login',{'username':'admin','password':PASSWORD})['data'];client.csrf=actor['csrf']
        cid=client.call('/api/conversations',{})['data']['id']
        with self.assertRaises(runner.CallError) as error:
            client.call('/api/conversations/'+cid+'/options',{'web_mode':'off'})
        self.assertEqual(error.exception.result['http_status'],400)
        client.call('/api/logout',{})
        code,report=self.run_corpus(isolated_cli=True)
        corpus=json.loads(CORPUS.read_text(encoding='utf-8'))
        expected=[(s['id'],i,text) for s in corpus['conversations'] for i,text in enumerate(s['turns'],1)]
        self.assertEqual([(t['sequence'],t['turn'],t['message']) for t in report['turns']],expected)
        self.assertEqual(report['attempted_streams'],20)
        self.assertEqual(len([a for a in self.server.audit if a['kind']=='stream']),20)
        for audit in self.server.audit:
            if audit['kind'] in ('stream','options','/api/logout'):
                self.assertTrue(audit['cookie'] and audit['csrf'] and audit['origin'])
        first=report['turns'][0]
        self.assertIn('saved',first)
        self.assertEqual([m['content'] for m in report['turns'][2]['saved']['messages'] if m['role']=='user'],corpus['conversations'][0]['turns'])
        timing=first['stream']['timing']
        self.assertGreaterEqual(timing['request_to_headers_seconds'],.07)
        self.assertGreater(timing['request_to_first_text_seconds'],timing['request_to_headers_seconds']+.04)
        self.assertGreaterEqual(timing['request_to_stream_end_seconds'],timing['request_to_first_text_seconds'])
        self.assertGreaterEqual(first['history_recovery_seconds'],.08)
        self.assertNotIn('client_total_seconds',first)
        self.assertNotIn(PASSWORD,json.dumps(report))
        self.assertNotIn('jarvis_session=',json.dumps(report))
        self.assertIn(code,(0,1))  # Controlled unavailable tool outcomes are failures, not quality acceptance.

    def test_configuration_failure_skips_its_sequence_and_preserves_later_results(self):
        self.server.config_error=2;self.server.logout_error=True
        code,report=self.run_corpus()
        self.assertEqual(code,1)
        self.assertEqual(report['primary_error']['phase'],'configure_conversation')
        self.assertEqual(report['primary_error']['http_status'],400)
        self.assertEqual(len(report['turns']),20)
        self.assertEqual(report['attempted_streams'],18)
        self.assertTrue(all('saved' in t for t in report['turns'][:3]))
        self.assertTrue(all(t['state']=='skipped_configuration' for t in report['turns'][3:5]))
        self.assertTrue(any('saved' in t for t in report['turns'][5:]))
        self.assertEqual(report['cleanup_errors'][0]['phase'],'logout')

    def test_partial_transport_and_history_errors_are_saved_without_losing_stream(self):
        self.server.transport_error=True;self.server.history_error=True
        code,report=self.run_corpus()
        self.assertEqual(code,1)
        self.assertEqual(report['attempted_streams'],20)
        first=report['turns'][0]
        self.assertEqual(first['state'],'stream_failed')
        self.assertEqual([e['phase'] for e in first['errors']],['stream','history'])
        self.assertEqual(first['errors'][0]['category'],'transport')
        self.assertEqual(first['stream']['events'][-1]['text'],'partial')
        self.assertIsNone(first['stream']['timing']['request_to_stream_end_seconds'])
        self.assertIn('saved',report['turns'][-1])

    def test_entire_corpus_is_rejected_before_credentials_or_any_request(self):
        original=json.loads(CORPUS.read_text(encoding='utf-8'))
        for mutate in (lambda c:c['conversations'][0].update(web_mode='off'),
                       lambda c:c['conversations'][-1]['turns'].append('extra'),
                       lambda c:c['conversations'][-1].update(id=c['conversations'][0]['id'])):
            invalid=copy.deepcopy(original);mutate(invalid)
            path=Path(self.directory.name)/'invalid.json';path.write_text(json.dumps(invalid),encoding='utf-8')
            with patch('builtins.input') as prompt,patch.object(runner.getpass,'getpass') as secret,patch('sys.stderr',io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    runner.main(['--ca',str(CERT),'--output',str(Path(self.directory.name)/'never.json'),
                                 '--deployed-sha','test','--profile','test','--corpus',str(path)])
                self.assertEqual(raised.exception.code,2)
                prompt.assert_not_called();secret.assert_not_called()
        self.assertEqual(self.server.audit,[])

    def test_existing_baseline_is_never_overwritten_or_authenticated(self):
        path=Path(self.directory.name)/'baseline.json'
        path.write_text('previous measurement',encoding='utf-8')
        with patch('builtins.input') as prompt,patch('sys.stderr',io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                runner.main(['--url',self.server.public_origin,'--ca',str(CERT),'--output',str(path),
                             '--deployed-sha','test','--profile','test'])
            self.assertEqual(raised.exception.code,2)
            prompt.assert_not_called()
        self.assertEqual(path.read_text(encoding='utf-8'),'previous measurement')
        self.assertEqual(self.server.audit,[])

    def test_terminal_protocol_over_real_authenticated_https(self):
        client=runner.Client(self.server.public_origin,str(CERT))
        client.csrf=client.call('/api/login',{'username':'admin','password':PASSWORD})['data']['csrf']
        cid=client.call('/api/conversations',{})['data']['id']
        timeout={'type':'done','finish_reason':'timeout','task_status':'incomplete'}
        stop={'type':'done','finish_reason':'stop','task_status':'resolved'}
        for events, expected in (([stop],[]),([timeout,{'type':'heartbeat'}],['event_after_done']),
                                 ([{'type':'heartbeat'}],['missing_done']),([timeout,stop],['contradictory_terminal']),
                                 ([stop,stop],['duplicate_terminal'])):
            with self.subTest(expected=expected):
                self.server.sse_events=events
                reply=client.call('/api/conversations/'+cid+'/stream',{'message':'Prueba sintética.'},stream=True)
                self.assertEqual([e['reason'] for e in reply['protocol_errors']],expected)
                self.assertEqual(reply['terminal'],next((e for e in events if e['type']=='done'),None))
                self.assertIsNotNone(reply['timing']['request_to_stream_end_seconds'])

    def test_timeout_plus_heartbeat_remains_server_failure_with_separate_protocol_issue(self):
        self.server.sse_events=[{'type':'done','finish_reason':'timeout','task_status':'incomplete'},{'type':'heartbeat'}]
        code,report=self.run_corpus()
        self.assertEqual(code,1)
        self.assertEqual(report['attempted_streams'],20)
        for turn in report['turns']:
            self.assertEqual(turn['state'],'generation_failed')
            self.assertEqual(turn['server_result']['finish_reason'],'timeout')
            self.assertEqual([e['category'] for e in turn['errors']],['server_result','protocol'])
            self.assertNotIn('missing_done',json.dumps(turn['errors']))

    def test_readiness_wait_is_separate_bounded_and_does_not_resend(self):
        client=runner.Client(self.server.public_origin,str(CERT))
        self.server.not_ready=1
        result=client.wait_ready(2)
        self.assertEqual(result['state'],'ready')
        self.assertEqual(len(result['attempts']),2)
        self.assertEqual(result['attempts'][0]['http_status'],503)
        self.assertGreaterEqual(result['seconds'],1)
        self.server.not_ready=100
        start=time.monotonic();result=client.wait_ready(.15)
        self.assertLess(time.monotonic()-start,.15+.3)
        self.assertEqual(result['state'],'budget_exhausted')
        self.assertFalse(any(a['kind']=='stream' for a in self.server.audit))
