import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from jarvis.coding.policy import TaskError
from jarvis.coding.results import report
import test_coding_tasks as fixtures


def load(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).resolve().parents[1]/'scripts'/(name+'.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


class ResultTest(unittest.TestCase):
    setUp=fixtures.CodingTasksTest.setUp
    step=fixtures.CodingTasksTest.step
    submit=fixtures.CodingTasksTest.submit
    def value(self,task,tests=None):
        return {'version':1,'task_id':task['id'],'repository':task['repository'],'branch':task['task_branch'],
                'revision':'b'*40,'base_sha':'a'*40,'changed_files':['test_demo.py'],'commits':['b'*40],
                'tests':tests if tests is not None else [{'command':['python','-m','unittest'],'exit_status':0,'revision':'b'*40}],'reviewed':True}
    def test_agent_claim_not_independent_and_failed_or_missing_tests(self):
        task=self.submit();self.step();self.provider.status='finished';self.step();task=self.service.get(task['owner'],task['id'])
        value=self.value(task)
        result=self.service.evidence(task['owner'],task['id'],value)
        self.assertEqual(result['tests']['status'],'reported_passed');self.assertFalse(result['review_ready'])
        value['tests'][0]['exit_status']=1
        result=self.service.evidence(task['owner'],task['id'],value,True)
        self.assertEqual(result['tests']['status'],'failed');self.assertFalse(result['review_ready'])
        result=self.service.evidence(task['owner'],task['id'],self.value(task,[]),True)
        self.assertEqual(result['tests']['status'],'no_tests');self.assertFalse(result['review_ready'])
        result=self.service.evidence(task['owner'],task['id'],self.value(task),True)
        self.assertTrue(result['review_ready']);self.assertEqual(result['tests']['status'],'passed')
    def test_evidence_owner_revision_and_branch_bound(self):
        task=self.submit();value=self.value(task)
        for key,other in [('task_id','other'),('repository','evil/repo'),('branch','main'),('base_sha','c'*40)]:
            with self.subTest(key=key),self.assertRaises(TaskError):report({**value,key:other},task)
        with self.assertRaises(TaskError):self.service.evidence(self.users['otheradmin'],task['id'],value,True)
        with self.assertRaises(TaskError):report({**value,'changed_files':['../secret']},task)
    def test_execution_finish_without_result_is_not_review_ready(self):
        task=self.submit();self.step();self.provider.status='finished';self.step()
        value=self.service.get(task['owner'],task['id'])
        self.assertTrue(value['execution_finished']);self.assertEqual(value['tests']['status'],'unavailable');self.assertFalse(value['review_ready'])
    def test_cancel_during_preflight_prevents_post(self):
        task=self.submit();original=self.provider.preflight
        def preflight(profile):
            self.service.cancel(task['owner'],task['id'])
            return original(profile)
        self.provider.preflight=preflight;self.step()
        self.assertEqual(self.provider.posts,0)
        self.assertEqual(self.service.get(task['owner'],task['id'])['state'],'cancelled')
    def test_cancel_races_finished_execution_without_stopping_sandbox(self):
        task=self.submit();self.step();self.service.cancel(task['owner'],task['id'])
        self.provider.status='finished';self.step()
        self.assertEqual(self.provider.pauses,0)
        value=self.service.get(task['owner'],task['id'])
        self.assertEqual(value['state'],'completed');self.assertTrue(value['execution_finished'])


    def test_monitor_retries_bounded_then_explicit_recovery_without_creation(self):
        task=self.submit();self.step();original=self.provider.conversation;calls=[]
        def failed(identifier):calls.append(identifier);raise TaskError('provider_disconnected',503)
        self.provider.conversation=failed
        for _ in range(12):self.now+=301;self.service.tick()
        self.assertEqual(len(calls),8)
        value=self.service.get(task['owner'],task['id']);self.assertTrue(value['monitor_suspended']);self.assertFalse(value['execution_finished'])
        self.provider.conversation=original
        self.service.watch(task['owner'],task['id']);self.step()
        self.assertEqual(self.provider.posts,1);self.assertEqual(self.service.get(task['owner'],task['id'])['state'],'running')


class DeliveryHttpTest(unittest.TestCase):
    setUp=fixtures.CodingHttpTest.setUp
    close=fixtures.CodingHttpTest.close
    call=fixtures.CodingHttpTest.call
    def test_attestation_credential_separate_and_cookie_refused(self):
        status,task=self.call('/api/coding/tasks',fixtures.request());self.assertEqual(status,202)
        value={'version':1,'task_id':task['id'],'repository':task['repository'],'branch':task['task_branch'],
               'revision':'b'*40,'base_sha':'a'*40,'changed_files':[],'commits':[],'tests':[]}
        key=Path(self.temp.name)/'evidence-key';key.write_text('e'*43)
        with patch.dict('os.environ',{'JARVIS_CODING_EVIDENCE_KEY_FILE':str(key)}):
            body={'owner':task['owner'],'task_id':task['id'],'report':value}
            self.assertEqual(self.call('/api/coding/evidence',body)[0],401)
            wrong={'Authorization':'Bearer '+'b'*43,'Content-Type':'application/json'}
            self.assertEqual(self.call('/api/coding/evidence',body,wrong)[0],401)
            right={**wrong,'Authorization':'Bearer '+'e'*43}
            self.assertEqual(self.call('/api/coding/evidence',body,right)[0],200)
            self.assertEqual(self.call('/api/coding/tasks',{'repository':[],'profile':'local','instruction':'synthetic','idempotency_key':'synthetic-invalid-repo'})[0],403)
    def test_http_backend_restart_preserves_task_and_session_no_post(self):
        from jarvis.interfaces.http import make_server
        from jarvis.config import Settings
        from jarvis.coding.service import TaskService
        import threading
        _,task=self.call('/api/coding/tasks',fixtures.request())
        provider=self.server.coding.provider
        self.server.coding.tick();self.assertEqual(provider.posts,1)
        self.close()
        self.server=make_server(Settings('127.0.0.1',0,'fake-test','test','ERROR',state_dir=self.temp.name))
        self.server.coding=TaskService(self.temp.name,self.server.auth,fixtures.policy(),provider)
        self.thread=threading.Thread(target=self.server.serve_forever);self.thread.start()
        status,value=self.call('/api/coding/tasks/'+task['id'])
        self.assertEqual(status,200);self.assertEqual(value['state'],'starting');self.assertEqual(provider.posts,1)


class DeploymentTest(unittest.TestCase):
    def setUp(self):
        # Synthetic repositories must not inherit developer credential helpers.
        # Windows patch.dict elsewhere can remove empty GIT_CONFIG_VALUE_n in
        # the process environment while leaving COUNT; isolate these fixtures.
        scope=patch.dict(os.environ,{'GIT_CONFIG_COUNT':'0'})
        scope.start();self.addCleanup(scope.stop)
    def test_dry_run_repeat_install_preserves_inputs_and_secrets(self):
        deploy=load('deploy_home')
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);files=[]
            for i in range(12):
                file=root/(str(i)+'.json');file.write_text('{"services":{}}');files.append(file)
            env=root/'.env.local';env.write_text('PRESERVE_PROFILE=existing\n')
            policy=root/'policy.json';policy.write_text(json.dumps(fixtures.policy().value))
            secrets=[]
            for i in range(3):
                file=root/('key'+str(i));file.write_text(str(i)*43);secrets.append(file)
            argv=['--project-directory',str(root),'--project-name','synthetic','--env-file',str(env),
                  '--policy',str(policy),'--openhands-key',str(secrets[0]),'--bridge-key',str(secrets[1]),'--evidence-key',str(secrets[2]),
                  '--openhands-origin','http://172.17.0.1:3000','--output',str(root/'coding.json')]
            for file in files:argv+=['--overlay',str(file)]
            args=deploy.parser().parse_args(argv);before=env.read_bytes()
            plan=deploy.prepare(args);self.assertFalse((root/'coding.json').exists());self.assertFalse(plan['restart_performed'])
            self.assertEqual(plan['preserved_overlays'],[str(p) for p in files]);self.assertIn('--env-file',plan['commands_for_operator_only'][0])
            args.install=True;first=deploy.prepare(args);second=deploy.prepare(args)
            self.assertTrue(first['changed']);self.assertFalse(second['changed']);self.assertIsNone(second['backup'])
            self.assertEqual(env.read_bytes(),before)
            self.assertNotIn('0'*43,json.dumps(first))
            generated=json.loads((root/'coding.json').read_text());self.assertNotIn('networks',generated['services']['jarvis-web'])
            self.assertNotIn('ports',generated['services']['jarvis-web'])
            args.overlay=args.overlay[:-1]
            with self.assertRaises(ValueError):deploy.prepare(args)
    def test_local_budget_and_default_disabled(self):
        from jarvis.coding.policy import Policy
        p=Path(__file__).resolve().parents[1]/'config/coding-tasks.example.json'
        value=Policy.load(p)
        with self.assertRaises(TaskError):value.admission()
        changed=json.loads(p.read_text());changed['profiles']['local']['billing']='paid'
        with self.assertRaises(TaskError):Policy(changed)
    def test_compose_integration_keeps_all_versioned_overlays_and_private_networks(self):
        import shutil
        if not shutil.which('docker'):self.skipTest('Compose client unavailable')
        deploy=load('deploy_home');root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp);env=directory/'env';env.write_text('JARVIS_MODEL_STORE_ID=synthetic-validation-store\n')
            for file in ['policy','oh','bridge','evidence','ca','bot']:(directory/file).write_text('synthetic-not-a-real-secret')
            generated=deploy.overlay(directory/'policy',directory/'oh',directory/'bridge',directory/'evidence','http://172.17.0.1:3000',directory/'ca',directory/'bot')
            path=directory/'coding.json';path.write_text(json.dumps(generated))
            files=['docker-compose.yml','docker-compose.local.yml','docker-compose.app.yml','docker-compose.tools.yml','docker-compose.search.yml','docker-compose.models.yml','docker-compose.voice.yml','docker-compose.recognition.yml','docker-compose.home-reset.yml','docker-compose.home.yml','docker-compose.https.yml']
            command=['docker','compose','--project-directory',str(root),'--env-file',str(env),'--profile','coding-telegram']
            for file in files:command+=['-f',str(root/file)]
            command+=['-f',str(path),'config','--format','json']
            result=subprocess.run(command,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            config=json.loads(result.stdout);web=config['services']['jarvis-web'];runtime=config['services']['llama-runtime']
            self.assertFalse(web.get('ports'));self.assertFalse(runtime.get('ports'))
            self.assertEqual(set(web['networks']),{'local-only'});self.assertEqual(set(runtime['networks']),{'local-only'})
            self.assertEqual(web['build']['dockerfile'],'deploy/Recognition.Dockerfile')
            self.assertEqual(web['environment']['JARVIS_PUBLIC_ORIGIN'],'https://jarvis.home')
            self.assertEqual(config['services']['jarvis-telegram']['build']['dockerfile'],'deploy/CodingBridge.Dockerfile')
            for service in config['services'].values():
                self.assertNotIn('docker.sock',str(service.get('volumes',[])))
                self.assertFalse(service.get('privileged',False))
    def test_trusted_guard_initializes_separate_branch_and_checks_identity(self):
        guard=load('coding_sandbox_guard')
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'repo';root.mkdir()
            def git(*args):return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
            git('init','-b','main');git('config','user.name','Synthetic');git('config','user.email','synthetic@example.invalid')
            git('remote','add','origin','https://github.com/fixture/demo.git')
            (root/'demo.txt').write_text('synthetic');git('add','.');git('commit','-m','synthetic base')
            task={'repository':'fixture/demo','base_sha':git('rev-parse','HEAD'),'task_branch':'jarvis/task-11111111-1111-4111-8111-111111111111'}
            manifest=Path(temp)/'manifest.json';manifest.write_text(json.dumps(task))
            with self.assertRaises(ValueError):guard.guard(root,manifest)
            result=guard.guard(root,manifest,True);self.assertEqual(result['branch'],task['task_branch'])
            git('switch','main')
            with self.assertRaises(ValueError):guard.guard(root,manifest)
    def test_collector_requires_correct_branch_and_records_actual_failed_test(self):
        collector=load('collect_coding_evidence')
        import sys
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            def git(*args):return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
            git('init','-b','main');git('config','user.name','Synthetic');git('config','user.email','synthetic@example.invalid')
            (root/'file').write_text('one');git('add','.');git('commit','-m','base');base=git('rev-parse','HEAD')
            git('switch','-c','jarvis/task-test');(root/'file').write_text('two');git('add','.');git('commit','-m','change')
            task={'id':'synthetic','repository':'fixture/demo','base_branch':'main','base_sha':base,'task_branch':'jarvis/task-test'}
            # Windows git normalizes root separators; collector canonicalizes it.
            value=collector.collect(root,task,[sys.executable,'-c','raise SystemExit(1)'])
            self.assertEqual(value['tests'][0]['exit_status'],1);self.assertEqual(value['changed_files'],['file'])
