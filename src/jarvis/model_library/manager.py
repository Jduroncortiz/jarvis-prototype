"""One bounded global mutation. No account DB, shell, remote scripts or LLM."""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import threading
import time

from jarvis.model_library.registry import Registry, operation_id, spec
from jarvis.model_library.network import HuggingFace, Cancellation
from jarvis.model_library.gguf import inspect
from jarvis.models.profiles import verify_artifact
from jarvis.model_library.errors import MESSAGES
from uuid import UUID

PENDING={'queued','metadata','downloading','verifying','activating','deleting'}


class LibraryError(ValueError):
    def __init__(self,code,status=400):super().__init__(MESSAGES.get(code,code));self.code,self.status=code,status


class Manager:
    def __init__(self,models,registry,store_id,runtime,network=None,mount_check=os.path.ismount):
        self.models=Path(models);self.store_id=store_id;self.mount_check=mount_check
        self.runtime,self.network=runtime,network or HuggingFace()
        self.validate_store()
        self.registry=Registry(registry,store_id)
        self.slot,self.lock=threading.Lock(),threading.Lock()
        self.cancelled,self.worker,self.active=None,None,None
        self.partials=self.models/'.jarvis-library-partials'
        try:
            if self.partials.is_symlink():raise LibraryError('model_path')
            self.partials.mkdir(exist_ok=True,mode=0o700)
            self.recover()
        except BaseException:self.registry.close();raise

    def validate_store(self):
        try:
            if not isinstance(self.store_id,str) or str(UUID(self.store_id))!=self.store_id:raise ValueError()
        except ValueError:raise LibraryError('model_store_identity',503) from None
        if self.models.is_symlink() or not self.models.is_dir() or not self.mount_check(self.models):raise LibraryError('model_mount_required',503)
        marker=self.models/'.jarvis-model-store.json'
        if marker.is_symlink() or not marker.is_file() or marker.stat().st_size>512:raise LibraryError('model_store_identity',503)
        document=json.loads(marker.read_text())
        if document!={'version':1,'store_id':self.store_id}:raise LibraryError('model_store_identity',503)

    def path(self,name):
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,150}\.gguf',name):raise LibraryError('model_path')
        path=self.models/name
        if path.is_symlink():raise LibraryError('model_symlink')
        return path

    def partial(self,key):
        operation_id(key)
        if self.partials.is_symlink():raise LibraryError('model_symlink')
        path=self.partials/(key+'.part')
        if path.is_symlink():raise LibraryError('model_symlink')
        return path

    def recover(self):
        with self.registry.lock:
            for op in self.registry.value['operations']:
                if op['stage'] in PENDING:
                    self.partial(op['id']).unlink(missing_ok=True)
                    op.update(stage='interrupted',error='manager_restarted')
                    entry=self.registry.value['entries'].get(op.get('target'))
                    if entry:entry['state']='error';entry['error']='manager_restarted'
            # Presence alone is not checksum verification or hardware acceptance.
            for entry in self.registry.value['entries'].values():
                path=self.path(entry['filename'])
                if path.exists() and entry.get('profile'):
                    try:verify_artifact(path,entry['size'],entry['sha256']);entry['state']='installed';entry['error']=None;entry['managed']=True
                    except (OSError,ValueError):entry.update(state='error',error='model_integrity')
                elif path.exists():
                    try:
                        self.verify(path,entry,lambda:None)
                        profile=inspect(path,entry)
                        entry.update(profile=profile.__dict__,state='installed',error=None,quantization='Q4_K_M')
                    except (OSError,ValueError):entry.update(state='error',error='model_integrity')
                elif entry.get('state')=='installed':entry.update(state='error',error='artifact_missing')
            self.registry.commit()

    def state(self,owner):
        try:runtime=self.runtime.status();runtime_error=None
        except Exception:runtime=None;runtime_error='runtime_unavailable'
        if runtime:
            native={p['id']:p for p in runtime.get('operations',[]) if isinstance(p,dict) and 'id' in p}
            changed=False
            with self.registry.lock:
                if not self.registry.failed:
                    for op in self.registry.value['operations']:
                        record=native.get(op.get('runtime_id',op['id']))
                        if (op['action']=='activate' and op['stage'] in ('interrupted','error') and record
                                and record.get('target')==op['target']):
                            if record['stage']=='ready':op.update(stage='complete',error=None,reconciled=True);changed=True
                            elif record['stage'] in ('rolled_back','rejected','unavailable'):
                                code='activation_'+record['stage']
                                if op.get('error')!=code:op.update(stage='error',error=code,reconciled=True);changed=True
                    if changed:self.registry.commit()
        snapshot=self.registry.snapshot()
        operations=snapshot.pop('operations')
        snapshot['operations']=[{k:v for k,v in op.items() if k not in ('owner','fingerprint','arguments')} for op in operations if op['owner']==owner]
        current=next((op for op in reversed(operations) if op['stage'] in PENDING),None)
        snapshot['current']={k:current.get(k) for k in ('stage','target','downloaded','total')} if current else None
        snapshot['runtime'],snapshot['runtime_error']=runtime,runtime_error
        transition=(runtime or {}).get('operation') or {}
        if not snapshot['current'] and transition.get('stage') in ('verifying','loading','rolling_back'):
            snapshot['current']={'stage':'activating','target':transition.get('target')}
        snapshot['free_bytes']=shutil.disk_usage(self.models).free
        snapshot['reserve_bytes']=1024**3
        for operation in snapshot['operations']:operation['error_message']=MESSAGES.get(operation.get('error'),operation.get('error'))
        entries=snapshot['entries']
        protected={v for v in ((snapshot.get('runtime') or {}).get('active'),(snapshot.get('runtime') or {}).get('configured')) if v}
        for entry in entries.values():
            entry['error_message']=MESSAGES.get(entry.get('error'),entry.get('error'))
            path=self.path(entry['filename'])
            entry['artifact_present']=path.exists()
            shared=any(other['id']!=entry['id'] and other['filename']==entry['filename'] and
                       (other.get('state')=='installed' or other['id'] in protected) for other in entries.values())
            entry['reclaim_bytes']=path.stat().st_size if path.exists() and not shared else 0
        return snapshot

    def create(self,owner,body):
        if not isinstance(owner,str) or not re.fullmatch('[0-9a-f]{64}',owner):raise LibraryError('owner')
        if not isinstance(body,dict) or set(body)!={'id','action','arguments'}:raise LibraryError('operation_contract')
        key=operation_id(body['id']);action=body['action'];args=body['arguments']
        if action not in ('register','install','activate','delete') or not isinstance(args,dict):raise LibraryError('operation_contract')
        if action=='register':args=spec(args);target=args['id']
        else:
            allowed={'model','confirm_name','confirm_bytes'} if action=='delete' else {'model'}
            if set(args)!=allowed or not isinstance(args.get('model'),str):raise LibraryError('operation_arguments')
            target=args['model']
        fingerprint=hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()
        with self.lock:
            if self.registry.failed:raise LibraryError('registry_write_failed',503)
            with self.registry.lock:
                for old in self.registry.value['operations']:
                    if old['id']==key:
                        if old['owner']!=owner:raise LibraryError('operation_owner',403)
                        if old['fingerprint']!=fingerprint:raise LibraryError('operation_conflict',409)
                        return {k:v for k,v in old.items() if k not in ('owner','fingerprint','arguments')}
                if not self.slot.acquire(blocking=False):raise LibraryError('library_busy',409)
                if action=='install':
                    dates=[stamp for stamp in self.registry.value.get('install_attempts',[]) if stamp>time.time()-3600]
                    if len(dates)>=4:self.slot.release();raise LibraryError('download_quota',429)
                    self.registry.value['install_attempts']=dates+[time.time()]
                op={'id':key,'owner':owner,'action':action,'target':target,'arguments':copy.deepcopy(args),
                    'fingerprint':fingerprint,'stage':'queued','created_at':time.time(),'downloaded':0,'total':0,'error':None}
                self.registry.value['operations'].append(op)
                self.registry.value['operations']=self.registry.value['operations'][-64:]
                try:self.registry.commit()
                except BaseException as error:
                    self.slot.release()
                    if isinstance(error,(OSError,ValueError)):raise LibraryError('registry_write_failed',503) from None
                    raise
                accepted={k:copy.deepcopy(v) for k,v in op.items() if k not in ('owner','fingerprint','arguments')}
            self.active=op;self.cancelled=Cancellation()
            self.worker=threading.Thread(target=self.run,args=(op,self.cancelled),name='jarvis-model-library',daemon=True)
            self.worker.start()
            return accepted

    def cancel(self,owner,key):
        operation_id(key)
        with self.lock:
            if not self.active or self.active['id']!=key:return {'cancelled':False}
            if self.active['owner']!=owner:raise LibraryError('operation_owner',403)
            if self.active['stage'] not in PENDING:return {'cancelled':False}
            if self.active['action'] not in ('install','register'):raise LibraryError('operation_not_cancellable',409)
            self.cancelled.cancel()
        return {'cancelled':True}

    def revoke(self,owner):
        with self.lock:
            if self.active and self.active['owner']==owner and self.active['action'] in ('install','register'):
                self.cancelled.cancel();return {'cancelled':True}
        return {'cancelled':False}

    def update(self,op,stage,**values):
        with self.registry.lock:op.update(stage=stage,**values);self.registry.commit()

    def protected(self):
        try:state=self.runtime.status()
        except Exception:raise LibraryError('runtime_unavailable',503) from None
        if not isinstance(state,dict) or not state.get('configured'):raise LibraryError('runtime_unavailable',503)
        operation=state.get('operation') or {}
        if operation.get('stage') in ('verifying','loading','rolling_back'):raise LibraryError('runtime_transition',409)
        return {value for value in (state.get('active'),state.get('configured')) if value}

    def run(self,op,cancel):
        started=time.monotonic();deadline=started+(300 if op['action']=='activate' else 900)
        def check():
            cancel.check()
            if time.monotonic()>=deadline:raise LibraryError('operation_timeout',504)
        entry=None
        try:
            self.validate_store();check()
            if op['action']=='register':
                self.update(op,'metadata')
                values=op['arguments'];data=self.network.metadata(values['repository'],values['revision'],values['filename'],cancel)
                check()
                if values['estimated_memory_mib']*1024**2 < data['size']+1024**3:raise LibraryError('model_memory_estimate')
                with self.lock,self.registry.lock:
                    check()
                    entries=self.registry.value['entries']
                    if values['id'] in entries:raise LibraryError('model_id_exists',409)
                    if len(entries)>=32:raise LibraryError('catalogue_limit')
                    for other in entries.values():
                        if other['filename']==values['filename'] and other['sha256']!=data['sha256']:raise LibraryError('artifact_conflict',409)
                    entries[values['id']]={**values,**data,'profile':None,'state':'available','managed':True,
                        'measured_memory_mib':None,'quantization':'pending metadata'}
                    op['stage']='complete'
                    self.registry.commit()
            else:
                entry=self.registry.snapshot()['entries'].get(op['target'])
                if not entry:raise LibraryError('model_not_found',404)
                protected=self.protected()
                if op['action'] in ('install','delete') and entry['id'] in protected:raise LibraryError('model_protected',409)
                if op['action']=='install' and not self.path(entry['filename']).exists() and any(
                        other['id'] in protected and other['filename']==entry['filename'] for other in self.registry.snapshot()['entries'].values()):
                    raise LibraryError('model_protected',409)
                if op['action']=='install':self.install(op,entry,cancel,deadline,check)
                elif op['action']=='delete':self.delete(op,entry,check)
                else:
                    if not entry.get('profile') or entry['state']!='installed':raise LibraryError('model_not_installed')
                    self.verify(self.path(entry['filename']),entry,check)
                    runtime_id=self.runtime.operation_id(op['owner'],op['id']) if hasattr(self.runtime,'operation_id') else op['id']
                    self.update(op,'activating',runtime_id=runtime_id)
                    try:self.runtime.activate(entry['id'],runtime_id)
                    except Exception:pass  # Lost ACK: reconcile by this same operation ID, never a new one.
                    accepted=False
                    while True:
                        check()
                        state=self.runtime.status()
                        current=next((p for p in state.get('operations',[]) if p['id']==runtime_id and p.get('target')==entry['id']),None)
                        if current:
                            accepted=True
                            if current['stage'] not in ('verifying','loading','rolling_back'):
                                if current['stage']!='ready':raise LibraryError('activation_'+current['stage'],409)
                                break  # Historical successful activation, not current availability.
                        elif not accepted:self.runtime.activate(entry['id'],runtime_id)
                        if cancel.event.wait(.25):check()
            self.update(op,'complete',seconds=time.monotonic()-started)
        except Exception as error:
            code=error.code if isinstance(error,LibraryError) else str(error) if isinstance(error,ValueError) and re.fullmatch('[a-z0-9_]{1,80}',str(error)) else 'storage_or_transport_error'
            stage='cancelled' if cancel.event.is_set() else 'error'
            if entry and op['action']=='install':
                with self.registry.lock:self.registry.value['entries'][entry['id']].update(state='incompatible' if code.startswith('gguf_') else 'error',error=code)
            self.update(op,stage,error=code,seconds=time.monotonic()-started)
        finally:
            try:self.partial(op['id']).unlink(missing_ok=True)
            except (OSError,ValueError):
                try:self.update(op,'error',error='partial_cleanup_failed')
                except (OSError,ValueError):pass
            finally:
                with self.lock:self.active=None;self.cancelled=None
                self.slot.release()

    def install(self,op,entry,cancel,deadline,check):
        target=self.path(entry['filename']);temporary=self.partial(op['id'])
        if target.exists():
            self.verify(target,entry,check)
            profile=inspect(target,entry,check)
        else:
            if shutil.disk_usage(self.models).free < entry['size']+1024**3:raise LibraryError('insufficient_space')
            self.update(op,'downloading',total=entry['size'])
            last=[0]
            def progress(size):
                check()
                if shutil.disk_usage(self.models).free < 1024**3:raise LibraryError('insufficient_space')
                if time.monotonic()-last[0]>.5:last[0]=time.monotonic();self.update(op,'downloading',downloaded=size)
            with temporary.open('xb') as output:
                self.network.transfer(f"https://huggingface.co/{entry['repository']}/resolve/{entry['revision']}/{entry['filename']}",
                    output,entry['size'],deadline,cancel,progress,entry['size'])
                output.flush();os.fsync(output.fileno())
            check();self.update(op,'verifying',downloaded=entry['size'])
            self.verify(temporary,entry,check)
            profile=inspect(temporary,entry,check);check()
            temporary.chmod(0o644)
        with self.lock,self.registry.lock:
            check()
            if temporary.exists():
                try:os.link(temporary,target)  # Atomic no-clobber, same filesystem.
                except FileExistsError:raise LibraryError('artifact_changed_retry',409) from None
                self.sync_models()
            self.registry.value['entries'][entry['id']].update(profile=profile.__dict__,state='installed',error=None,managed=True,
                quantization='Q4_K_M',verified_at=time.time())
            op['stage']='complete'
            self.registry.commit()

    @staticmethod
    def verify(path,entry,check):
        if path.is_symlink() or path.stat().st_size!=entry['size']:raise LibraryError('model_integrity')
        digest=hashlib.sha256()
        with path.open('rb') as source:
            while block:=source.read(1024*1024):check();digest.update(block)
        if digest.hexdigest()!=entry['sha256']:raise LibraryError('model_integrity')

    def delete(self,op,entry,check):
        self.update(op,'deleting');check()
        if not entry.get('managed'):raise LibraryError('legacy_model_operator_required')
        protected=self.protected()
        shared=any(e['id']!=entry['id'] and e['filename']==entry['filename'] and (e.get('state')=='installed' or e['id'] in protected)
                   for e in self.registry.snapshot()['entries'].values())
        target=self.path(entry['filename']);size=target.stat().st_size if target.exists() and not shared else 0
        args=op['arguments']
        if args['confirm_name']!=entry['name'] or type(args['confirm_bytes']) is not int or args['confirm_bytes']!=size:raise LibraryError('delete_confirmation')
        if entry['id'] in self.protected():raise LibraryError('model_protected',409)
        if target.exists() and not shared:target.unlink()
        self.sync_models()
        with self.registry.lock:
            self.registry.value['entries'][entry['id']].update(state='available',error=None)
            for old in self.registry.value['operations']:
                if old['target']==entry['id']:self.partial(old['id']).unlink(missing_ok=True)
            self.registry.commit()

    def sync_models(self):
        if os.name!='nt':
            fd=os.open(self.models,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)

    def close(self):
        with self.lock:
            if self.cancelled:self.cancelled.cancel()
            worker=self.worker
        if worker:worker.join(10)
        if worker and worker.is_alive():raise RuntimeError('model_worker_not_stopped')
        self.registry.close()
