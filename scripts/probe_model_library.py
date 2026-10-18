"""Opt-in real local install/activate/restore/delete/reinstall; synthetic state only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import socket
import sys
import threading
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT/'deploy'))
from runtime import RuntimeServer,Child
from jarvis.models.control import ModelControl
from jarvis.models.local import LocalProvider
from jarvis.models.profiles import load_profile
from jarvis.models.base import ModelRequest
from jarvis.security import AccessPolicy
from jarvis.i18n import using
from jarvis.model_library.client import RuntimeClient
from jarvis.model_library.manager import Manager
from jarvis.model_library.registry import SEED


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--startup-timeout',type=int,default=120)
    parser.add_argument('--initial-profile',default='qwen2.5-1.5b-instruct-q4_k_m')
    args=parser.parse_args()
    args.models=args.models.resolve();args.binary=args.binary.resolve();args.output=args.output.resolve()
    if ROOT/'.validation' not in args.models.parents or ROOT/'.validation' not in args.output.parents:
        parser.error('Only isolated stores below this checkout .validation are accepted, never production /srv/data.')
    args.output.mkdir(parents=True,exist_ok=False)
    if not args.models.is_dir() or args.models.is_symlink():raise ValueError('test_models_directory')
    with socket.socket() as probe:probe.bind(('127.0.0.1',8082))
    marker=args.models/'.jarvis-model-store.json'
    if marker.exists():store_id=json.loads(marker.read_text())['store_id']
    else:
        store_id=str(uuid4())
        with marker.open('x') as output:json.dump({'version':1,'store_id':store_id},output)
    keyfile,controlfile=args.output/'test-service-key',args.output/'test-control-key'
    keyfile.write_text(secrets.token_hex(32));controlfile.write_text(secrets.token_hex(32))
    report={'kind':'REAL GGUF + REAL HF DOWNLOAD / LOCAL WSL, NOT DOCKER OR I7',
            'platform':platform.platform(),'actions':[],'acceptance':'physical_i7_pending'}
    import subprocess
    report['code_sha']=subprocess.check_output(['git','-c','safe.directory=*','rev-parse','HEAD'],text=True).strip()
    report['worktree_dirty']=bool(subprocess.check_output(['git','-c','safe.directory=*','status','--porcelain'],text=True).strip())
    digest=hashlib.sha256()
    for directory in ('src','config','deploy'):
        for path in sorted((ROOT/directory).rglob('*')):
            if path.is_file() and path.suffix in ('.py','.js','.json','.yml'):
                digest.update(str(path.relative_to(ROOT)).encode());digest.update(path.read_bytes())
    report['source_tree_sha256']=digest.hexdigest()
    def save():(args.output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    old=load_profile(args.initial_profile)
    lock=json.loads((ROOT/'config/local-cpu-lock.json').read_text())
    def factory(profile):
        model=args.models/profile.model_file;command=profile.runtime_command(model);command[0]=str(args.binary)
        return Child(command,model,{**profile.artifact(),'llama_commit':lock['llama_commit']})
    child=factory(old)
    server=RuntimeServer(('127.0.0.1',0),child,profile=old)
    server.access=AccessPolicy(keyfile,f'http://127.0.0.1:{server.server_port}')
    server.manager_key=controlfile.read_text()
    control=args.output/'runtime-state';control.mkdir()
    server.control=ModelControl(server,factory,control,args.models,6144)
    thread=threading.Thread(target=server.serve_forever);thread.start()
    manager=None
    try:
        child.start();child.start_monitor();server.control.start_observer()
        limit=time.monotonic()+args.startup_timeout
        while server.control.view()['active']!=old.id:
            try:
                import urllib.request
                with urllib.request.urlopen('http://127.0.0.1:8082/props',timeout=1) as response:
                    props=json.loads(response.read(65537))
                template=props.get('chat_template')
                report['initial_probe']={'template_sha256':hashlib.sha256(template.encode()).hexdigest() if isinstance(template,str) else None,
                    'template_type':type(template).__name__,'model_alias':props.get('model_alias'),
                    'model_aliases':props.get('model_aliases'),'n_ctx':props.get('default_generation_settings',{}).get('n_ctx'),
                    'gguf_template_sha256':old.template_sha256,'expected_runtime_template':old.runtime_template_sha256}
                save()
            except Exception:pass
            if time.monotonic()>=limit:raise TimeoutError('initial_runtime_ready')
            time.sleep(.2)
        runtime=RuntimeClient(keyfile,controlfile,'127.0.0.1',server.server_port)
        manager=Manager(args.models,args.output/'registry',store_id,runtime,mount_check=lambda path:True)
        os.environ['JARVIS_MODEL_REGISTRY']=str(manager.registry.path)
        owner='a'*64
        def action(kind,arguments):
            identifier=str(uuid4());started=time.monotonic()
            manager.create(owner,{'id':identifier,'action':kind,'arguments':arguments})
            while True:
                record=next(op for op in manager.registry.snapshot()['operations'] if op['id']==identifier)
                if record['stage'] not in ('queued','metadata','downloading','verifying','activating','deleting'):
                    # Worker resource cleanup, not merely its terminal metadata.
                    manager.worker.join(10)
                    report['actions'].append({'action':kind,'seconds':time.monotonic()-started,
                        'operation':{k:v for k,v in record.items() if k not in ('owner','fingerprint','arguments')},
                        'active':server.control.view()['active']});save()
                    if record['stage']!='complete':raise RuntimeError(record.get('error') or 'operation_failed')
                    return
                if time.monotonic()-started>920:raise TimeoutError('probe_budget')
                time.sleep(.2)
        action('install',{'model':SEED['id']})
        action('activate',{'model':SEED['id']})
        provider=LocalProvider(host='127.0.0.1',port=server.server_port,profile_id=SEED['id']);provider.control_key=keyfile.read_text()
        started=time.monotonic();first=None;text='';finish=None;usage={}
        with using('en'):
            request=ModelRequest(str(uuid4()),'Say hello in one sentence.',max_tokens=64,timeout=120)
            report['effective_synthetic_input']=provider._payload(request,stream=True)
            report['effective_synthetic_input']['stream_options']={'include_usage':True}
            try:
                for delta in provider.stream(request):
                    if delta.text and first is None:first=time.monotonic()-started
                    text+=delta.text
                    if delta.finish_reason:finish=delta.finish_reason;usage={'prompt_tokens':delta.prompt_tokens,'completion_tokens':delta.completion_tokens}
                report['generation']={'text':text,'finish_reason':finish,'usage':usage,'first_text_seconds':first,'seconds':time.monotonic()-started}
            except Exception as error:report['generation']={'error':getattr(error,'code',type(error).__name__),'seconds':time.monotonic()-started}
        process=server.child.process
        if process:
            try:report['new_model_proc_memory']=[line for line in Path(f'/proc/{process.pid}/status').read_text().splitlines() if line.startswith(('VmRSS:','VmHWM:'))]
            except OSError:pass
        save()
        action('activate',{'model':old.id})
        entry=manager.state(owner)['entries'][SEED['id']]
        action('delete',{'model':SEED['id'],'confirm_name':entry['name'],'confirm_bytes':entry['reclaim_bytes']})
        action('install',{'model':SEED['id']})
        manager.close();manager=None
        manager=Manager(args.models,args.output/'registry',store_id,runtime,mount_check=lambda path:True)
        report['restart_state']=manager.state(owner)['entries'][SEED['id']]['state']
        report['mount_validation']='bypassed only in this local probe; physical bind-mount acceptance pending'
    finally:
        if manager:manager.close()
        server.shutdown();thread.join(5);server.control.close();server.child.stop();server.server_close()
        report['remaining_threads']=[t.name for t in threading.enumerate() if t is not threading.main_thread()]
        report['child_remaining']=server.child.process is not None
        os.environ.pop('JARVIS_MODEL_REGISTRY',None)
        keyfile.unlink(missing_ok=True);controlfile.unlink(missing_ok=True);save()


if __name__=='__main__':main()
