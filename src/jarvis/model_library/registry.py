"""Single-writer atomic catalogue; readonly projections are consumed by runtime/web."""
import copy
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import unicodedata
from uuid import UUID

from jarvis.models.profiles import PROFILE_PATH

SEED = {'id':'qwen2.5-0.5b-instruct-q4_k_m','name':'Qwen2.5 0.5B Instruct Q4_K_M',
        'repository':'Qwen/Qwen2.5-0.5B-Instruct-GGUF','revision':'9217f5db79a29953eb74d5343926648285ec7e67',
        'filename':'qwen2.5-0.5b-instruct-q4_k_m.gguf','size':491400032,
        'sha256':'74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db',
        'license':'apache-2.0','estimated_memory_mib':2048,'measured_memory_mib':None,
        'quantization':'Q4_K_M (metadata pending)','state':'available','profile':None,'managed':True}


def operation_id(value):
    if not isinstance(value,str) or len(value)!=36 or str(UUID(value))!=value:raise ValueError('operation_id')
    return value


def spec(values):
    if not isinstance(values,dict) or set(values)!={'id','name','repository','revision','filename','estimated_memory_mib'}:
        raise ValueError('model_spec')
    values={**values}
    if isinstance(values.get('name'),str):
        values['name']=unicodedata.normalize('NFC',values['name'])
        try:values['name'].encode('utf-8')
        except UnicodeError:raise ValueError('model_name') from None
    patterns={'id':r'[a-z0-9][a-z0-9._-]{2,95}','repository':r'[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+',
              'revision':r'[a-f0-9]{40}','filename':r'[A-Za-z0-9][A-Za-z0-9._-]{0,150}\.gguf'}
    for key,pattern in patterns.items():
        if not isinstance(values[key],str) or not re.fullmatch(pattern,values[key]):raise ValueError('model_'+key)
    if not isinstance(values['name'],str) or not 1<=len(values['name'])<=120 or any(ord(c)<32 for c in values['name']):raise ValueError('model_name')
    memory=values['estimated_memory_mib']
    if type(memory) is not int or not 1024<=memory<=6144:raise ValueError('model_memory_estimate')
    return values


class Registry:
    def __init__(self, directory, store_id):
        self.directory=Path(directory)
        if self.directory.is_symlink():raise ValueError('registry_symlink')
        self.directory.mkdir(parents=True,exist_ok=True)
        self.path=self.directory/'registry.json'
        if self.path.is_symlink():raise ValueError('registry_symlink')
        self.lock=threading.RLock()
        lock=self.directory/'.writer.lock'
        if lock.is_symlink():raise ValueError('registry_symlink')
        self.fd=os.open(lock,os.O_CREAT|os.O_RDWR|getattr(os,'O_NOFOLLOW',0),0o600)
        try:
            if os.name=='nt':
                import msvcrt
                if os.fstat(self.fd).st_size==0:os.write(self.fd,b'0')
                os.lseek(self.fd,0,os.SEEK_SET);msvcrt.locking(self.fd,msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BaseException:
            os.close(self.fd);self.fd=None;raise
        try:self.initialize(store_id)
        except BaseException:self.close();raise

    def initialize(self,store_id):
        if self.path.exists():
            if self.path.stat().st_size>1024*1024:raise ValueError('registry_limit')
            self.value=json.loads(self.path.read_text(encoding='utf-8'))
            if self.value.get('version')!=1 or self.value.get('store_id')!=store_id:raise ValueError('registry_store_identity')
        else:
            entries={}
            for profile in json.loads(PROFILE_PATH.read_text(encoding='utf-8'))['profiles']:
                entries[profile['id']]={'id':profile['id'],'name':profile['display_name'],'repository':profile['repository'],
                    'revision':profile['revision'],'filename':profile['model_file'],'size':profile['model_bytes'],
                    'sha256':profile['model_sha256'],'profile':profile,'license':'apache-2.0',
                    'estimated_memory_mib':profile['deployment_memory_mib'],'measured_memory_mib':None,
                    'quantization':'Q4_K_M','state':'available','managed':False}
            entries[SEED['id']]=copy.deepcopy(SEED)
            self.value={'version':1,'store_id':store_id,'entries':entries,'operations':[]}
            self.commit()
        self.committed=copy.deepcopy(self.value)
        self.failed=False

    def snapshot(self):
        with self.lock:
            value=copy.deepcopy(self.committed if self.failed else self.value)
            if self.failed:value['registry_error']='registry_write_failed'
            return value

    def commit(self):
        with self.lock:
            try:self.write()
            except BaseException:self.failed=True;raise
            self.committed=copy.deepcopy(self.value);self.failed=False

    def write(self):
        with self.lock:
            raw=json.dumps(self.value,ensure_ascii=False).encode('utf-8')
            if len(raw)>1024*1024:raise ValueError('registry_limit')
            with tempfile.NamedTemporaryFile(dir=self.directory,prefix='.registry-',delete=False) as output:
                temporary=Path(output.name);output.write(raw);output.flush();os.fsync(output.fileno())
            try:
                temporary.chmod(0o644);temporary.replace(self.path)
                if os.name!='nt':
                    fd=os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY)
                    try:os.fsync(fd)
                    finally:os.close(fd)
            finally:temporary.unlink(missing_ok=True)

    def close(self):
        if self.fd is not None:os.close(self.fd);self.fd=None
