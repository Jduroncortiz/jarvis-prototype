import copy
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import struct
import tempfile
import threading
import io
from email.message import Message
import importlib.util
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from jarvis.model_library.manager import Manager,LibraryError
from jarvis.model_library.registry import spec
from jarvis.model_library.network import destination
from jarvis.models.profiles import load_profile,load_profiles

TEMPLATE='{{ messages }}'
OWNER='a'*64


def gguf():
    string=lambda text:struct.pack('<Q',len(text.encode()))+text.encode()
    fields=[('general.architecture',8,string('qwen2')),('general.file_type',4,struct.pack('<I',15)),
            ('tokenizer.chat_template',8,string(TEMPLATE)),('qwen2.context_length',4,struct.pack('<I',32768))]
    raw=b'GGUF'+struct.pack('<IQQ',3,1,len(fields))+b''.join(string(key)+struct.pack('<I',kind)+value for key,kind,value in fields)
    return raw+b'\0'*(2048-len(raw))


class Runtime:
    def __init__(self):self.active='legacy';self.calls=[];self.pending=False
    def status(self):
        return {'active':self.active,'configured':self.active,'readiness':{'status':'ready'},
                'operation':{'stage':'loading'} if self.pending else None,
                'operations':[{'id':key,'target':model,'stage':'ready'} for model,key in self.calls]}
    def activate(self,model,key):self.calls.append((model,key));self.active=model


class Network:
    def __init__(self):self.raw=gguf();self.calls=0;self.slow=False;self.bad=False;self.started=threading.Event()
    def metadata(self,*args):return {'size':len(self.raw),'sha256':hashlib.sha256(self.raw).hexdigest(),'license':'test-only'}
    def transfer(self,url,output,maximum,deadline,cancel,progress,exact):
        self.calls+=1;self.started.set()
        for at in range(0,len(self.raw),64):
            cancel.check()
            output.write((b'x'*64 if self.bad else self.raw[at:at+64]))
            progress(at+64)
            if self.slow:time.sleep(.015)


class ModelLibraryTest(unittest.TestCase):
    def test_runtime_template_mapping_is_exact_and_commit_scoped(self):
        profile=load_profile()
        self.assertEqual(profile.template_sha256,'d5495a1e5db0611132a97e46a65dbb64a642a499421228b9c8b93229097fa9a4')
        self.assertEqual(profile.runtime_template_sha256,'4e9918361c284a93880606d182d64da6a9fe97cdc1f5c5a78c1c8840444246fc')
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.models=self.root/'models';self.models.mkdir();self.store=str(uuid4())
        (self.models/'.jarvis-model-store.json').write_text(json.dumps({'version':1,'store_id':self.store}))
        self.network,self.runtime=Network(),Runtime()
        vetted=asdict(load_profile());vetted['template_sha256']=hashlib.sha256(TEMPLATE.encode()).hexdigest()
        self.vetted=self.root/'vetted.json';self.vetted.write_text(json.dumps({'version':1,'profiles':[vetted]}))
        self.patch=patch('jarvis.model_library.gguf.PROFILE_PATH',self.vetted);self.patch.start();self.addCleanup(self.patch.stop)
        self.manager=self.open();self.addCleanup(lambda:self.manager.close())
        self.values={'id':'synthetic-model','name':'Modelo sintético','repository':'Synthetic/Test',
                     'revision':'b'*40,'filename':'synthetic.gguf','estimated_memory_mib':2048}
    def open(self):return Manager(self.models,self.root/'registry',self.store,self.runtime,self.network,mount_check=lambda p:True)
    def job(self,action,args,owner=OWNER,wait=True,key=None):
        body={'id':key or str(uuid4()),'action':action,'arguments':args}
        result=self.manager.create(owner,body)
        if wait:
            self.manager.worker.join(5);self.assertFalse(self.manager.worker.is_alive())
            result=next(op for op in self.manager.registry.snapshot()['operations'] if op['id']==body['id'])
        return result,body
    def register(self):
        result,_=self.job('register',self.values);self.assertEqual(result['stage'],'complete',result)
    def install(self):
        result,_=self.job('install',{'model':self.values['id']});self.assertEqual(result['stage'],'complete',result)

    def test_install_activate_restore_delete_reinstall_and_shared_registry(self):
        self.register();self.install();profile=load_profile(self.values['id'],self.manager.registry.path)
        self.assertEqual(profile.model_sha256,hashlib.sha256(self.network.raw).hexdigest())
        result,_=self.job('activate',{'model':self.values['id']});self.assertEqual(result['stage'],'complete')
        self.assertEqual(self.runtime.active,self.values['id'])
        result,_=self.job('delete',{'model':self.values['id'],'confirm_name':self.values['name'],'confirm_bytes':len(self.network.raw)})
        self.assertEqual(result['error'],'model_protected');self.assertTrue((self.models/self.values['filename']).exists())
        self.runtime.active='legacy'
        result,_=self.job('delete',{'model':self.values['id'],'confirm_name':'wrong','confirm_bytes':len(self.network.raw)})
        self.assertEqual(result['error'],'delete_confirmation')
        result,_=self.job('delete',{'model':self.values['id'],'confirm_name':self.values['name'],'confirm_bytes':len(self.network.raw)})
        self.assertEqual(result['stage'],'complete');self.assertFalse((self.models/self.values['filename']).exists())
        self.assertEqual(load_profile(self.values['id'],self.manager.registry.path),profile) # Historical identity retained.
        self.install();self.assertEqual(self.network.calls,2)
        self.manager.close();self.manager=self.open()
        self.assertEqual(self.manager.state(OWNER)['entries'][self.values['id']]['state'],'installed')

    def test_cancel_owner_dedup_busy_and_slot_recovery(self):
        self.register();self.network.slow=True
        result,body=self.job('install',{'model':self.values['id']},wait=False)
        self.assertTrue(self.network.started.wait(2))
        self.assertEqual(self.manager.create(OWNER,body)['id'],body['id'])
        with self.assertRaises(LibraryError) as error:self.manager.cancel('c'*64,body['id'])
        self.assertEqual(error.exception.status,403)
        with self.assertRaises(LibraryError):self.job('install',{'model':self.values['id']},wait=False)
        self.assertEqual(self.manager.state('c'*64)['operations'],[])
        self.manager.cancel(OWNER,body['id']);self.manager.worker.join(3)
        self.assertFalse(self.manager.worker.is_alive());self.assertFalse((self.models/self.values['filename']).exists())
        self.assertEqual(list(self.manager.partials.iterdir()),[])
        self.network.slow=False;self.install();self.assertEqual(self.network.calls,2)

    def test_bad_hash_low_space_and_no_clobber(self):
        self.register();self.network.bad=True
        result,_=self.job('install',{'model':self.values['id']});self.assertEqual(result['error'],'model_integrity')
        self.assertFalse((self.models/self.values['filename']).exists())
        self.network.bad=False;before=self.network.calls
        with patch('jarvis.model_library.manager.shutil.disk_usage',return_value=SimpleNamespace(free=100)):
            result,_=self.job('install',{'model':self.values['id']})
        self.assertEqual(result['error'],'insufficient_space');self.assertEqual(self.network.calls,before)
        target=self.models/self.values['filename'];target.write_bytes(b'original artifact')
        result,_=self.job('install',{'model':self.values['id']})
        self.assertEqual(target.read_bytes(),b'original artifact');self.assertEqual(result['stage'],'error')

    def test_restart_removes_only_owned_partial_and_missing_file_not_installed(self):
        self.register();self.install();key=str(uuid4());owned=self.manager.partial(key);owned.write_bytes(b'incomplete')
        foreign=self.manager.partials/'not-owned.part';foreign.write_bytes(b'leave alone')
        with self.manager.registry.lock:
            self.manager.registry.value['operations'].append({'id':key,'owner':OWNER,'action':'install','target':self.values['id'],'stage':'downloading'})
            self.manager.registry.commit()
        (self.models/self.values['filename']).unlink();self.manager.close();self.manager=self.open()
        self.assertFalse(owned.exists());self.assertTrue(foreign.exists())
        self.assertNotEqual(self.manager.state(OWNER)['entries'][self.values['id']]['state'],'installed')
        self.install()

    def test_two_writers_forbidden_and_runtime_transition_blocks_delete(self):
        with self.assertRaises(OSError):self.open()
        self.register();self.install();self.runtime.pending=True
        result,_=self.job('delete',{'model':self.values['id'],'confirm_name':self.values['name'],'confirm_bytes':len(self.network.raw)})
        self.assertEqual(result['error'],'runtime_transition');self.assertTrue((self.models/self.values['filename']).exists())

    def test_shared_artifact_retained_until_last_installed_reference(self):
        self.register();self.install()
        values={**self.values,'id':'synthetic-alias','name':'Alias'}
        self.job('register',values);self.job('install',{'model':values['id']})
        entry=self.manager.state(OWNER)['entries'][self.values['id']];self.assertEqual(entry['reclaim_bytes'],0)
        result,_=self.job('delete',{'model':self.values['id'],'confirm_name':self.values['name'],'confirm_bytes':0})
        self.assertEqual(result['stage'],'complete');self.assertTrue((self.models/self.values['filename']).exists())

    def test_mount_identity_paths_and_metadata_validation(self):
        with self.assertRaises(LibraryError):Manager(self.models,self.root/'other',self.store,self.runtime,mount_check=lambda p:False)
        with self.assertRaises(LibraryError):Manager(self.models,self.root/'other','wrong',self.runtime,mount_check=lambda p:True)
        for key,value in (('filename','../escape.gguf'),('revision','main'),('repository','https://evil.invalid/a')):
            with self.assertRaises(ValueError):spec({**self.values,key:value})
        self.assertEqual(spec({**self.values,'name':'El an\u0303o'})['name'],'El año')
        for url in ('http://huggingface.co/model','https://127.0.0.1/a','https://huggingface.co.evil.invalid/a',
                    'https://huggingface.co@127.0.0.1/a','https://huggingface.co:444/a'):
            with self.assertRaises(ValueError):destination(url)
        self.assertEqual(destination('https://huggingface.co/Synthetic/Test/resolve/'+'a'*40+'/model.gguf').hostname,'huggingface.co')

    def test_invalid_gguf_does_not_publish_or_create_profile(self):
        self.network.raw=b'X'*2048;self.register()
        result,_=self.job('install',{'model':self.values['id']});self.assertEqual(result['error'],'gguf_version')
        self.assertFalse((self.models/self.values['filename']).exists())
        with self.assertRaises(ValueError):load_profile(self.values['id'],self.manager.registry.path)

    def test_crash_after_atomic_publish_reconciles_verified_artifact(self):
        self.register();(self.models/self.values['filename']).write_bytes(self.network.raw)
        self.manager.close();self.manager=self.open()
        entry=self.manager.state(OWNER)['entries'][self.values['id']]
        self.assertEqual(entry['state'],'installed');self.assertIsNotNone(entry['profile'])

    def test_registry_write_failure_keeps_last_committed_view_and_blocks_mutations(self):
        before=self.manager.registry.snapshot()
        with patch.object(self.manager.registry,'write',side_effect=OSError('controlled disk failure')):
            with self.assertRaises(LibraryError) as error:self.job('register',self.values,wait=False)
        self.assertEqual(error.exception.status,503)
        current=self.manager.registry.snapshot()
        self.assertEqual(current['entries'],before['entries']);self.assertEqual(current['operations'],before['operations'])
        self.assertEqual(current['registry_error'],'registry_write_failed')
        with self.assertRaises(LibraryError):self.job('register',self.values,wait=False)

    def test_persistent_install_quota_not_bypassed_by_new_ids(self):
        self.register()
        for _ in range(4):self.install()
        with self.assertRaises(LibraryError) as error:self.job('install',{'model':self.values['id']})
        self.assertEqual(error.exception.status,429)
        with self.manager.registry.lock:
            self.manager.registry.value['install_attempts']=[time.time()-3601]*4;self.manager.registry.commit()
        self.install()

    def test_runtime_requires_separate_manager_key_before_reading_activation_body(self):
        path=Path(__file__).resolve().parents[1]/'deploy/runtime.py'
        module_spec=importlib.util.spec_from_file_location('library_runtime_guard',path)
        module=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(module)
        from unittest.mock import Mock
        handler=object.__new__(module.Handler)
        handler.path='/activate';handler.headers=Message();handler.send_json=Mock()
        handler.server=SimpleNamespace(control=Mock(),access=SimpleNamespace(allows=lambda headers:True),manager_key='e'*64)
        handler.rfile=Mock();handler.connection=Mock()
        module.Handler.do_POST(handler)
        self.assertEqual(handler.send_json.call_args.args[1],403);handler.rfile.read.assert_not_called()
        raw=json.dumps({'profile':'synthetic','operation_id':str(uuid4())}).encode()
        handler.headers['X-Jarvis-Manager-Key']='e'*64;handler.headers['Content-Length']=str(len(raw))
        handler.rfile=io.BytesIO(raw);handler.server.control.activate.return_value={'stage':'verifying'}
        module.Handler.do_POST(handler);self.assertEqual(handler.send_json.call_args.args[1],202)
        handler.server.control.activate.assert_called_once()

    def test_activation_lost_ack_and_restart_reconciliation_do_not_repeat(self):
        self.register();self.install()
        original=self.runtime.activate
        def lost(model,key):original(model,key);raise OSError('controlled lost ACK')
        self.runtime.activate=lost
        result,_=self.job('activate',{'model':self.values['id']})
        self.assertEqual(result['stage'],'complete');self.assertEqual(len(self.runtime.calls),1)
        with self.manager.registry.lock:
            self.manager.registry.value['operations'][-1].update(stage='interrupted',error='manager_restarted')
            self.manager.registry.commit()
        self.runtime.active='another-current-model'
        state=self.manager.state(OWNER)
        self.assertEqual(state['operations'][-1]['stage'],'complete')
        self.assertEqual(state['runtime']['active'],'another-current-model')
        self.assertEqual(len(self.runtime.calls),1)

    def test_runtime_operation_identity_scoped_to_owner_and_service_secret(self):
        from jarvis.model_library.client import RuntimeClient
        key=self.root/'key';control=self.root/'control';key.write_text('e'*64);control.write_text('f'*64)
        client=RuntimeClient(key,control,'127.0.0.1',8081);identifier=str(uuid4())
        first=client.operation_id(OWNER,identifier)
        self.assertNotEqual(first,identifier);self.assertNotEqual(first,client.operation_id('b'*64,identifier))
        self.assertEqual(first,client.operation_id(OWNER,identifier))

    @unittest.skipIf(__import__('os').name=='nt','Unprivileged Windows symlink creation is not available')
    def test_symlink_artifact_and_partial_cannot_escape_store(self):
        self.register();outside=self.root/'outside';outside.write_bytes(b'keep')
        (self.models/self.values['filename']).symlink_to(outside)
        result,_=self.job('install',{'model':self.values['id']})
        self.assertEqual(result['error'],'model_symlink');self.assertEqual(outside.read_bytes(),b'keep')
        key=str(uuid4());(self.manager.partials/(key+'.part')).symlink_to(outside)
        with self.assertRaises(LibraryError):self.manager.partial(key)
        self.assertEqual(outside.read_bytes(),b'keep')


if __name__=='__main__':unittest.main()
