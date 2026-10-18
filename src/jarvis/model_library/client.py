"""Fixed internal endpoints; browser credentials never cross this boundary."""
import hashlib
import hmac
from http.client import HTTPException
import json
from pathlib import Path
import time
from uuid import UUID

from jarvis.model_library.manager import LibraryError
from jarvis.tools.general import InternalConnection, fixed_addresses
from jarvis.tools.web import NetworkDeadline


class RPC:
    def __init__(self,key_file,host,port,hosts):
        if host not in hosts:raise ValueError('library_internal_endpoint')
        self.key=Path(key_file).read_text(encoding='ascii').strip()
        if not 32<=len(self.key)<=256 or not self.key.isalnum():raise ValueError('library_internal_key')
        self.host,self.port=host,port

    def rpc(self,path,body=None,headers=None):
        guard=NetworkDeadline(time.monotonic()+3);connection=response=None
        try:
            guard.start()
            address='127.0.0.1' if self.host=='127.0.0.1' else fixed_addresses(guard.deadline,None,self.host)[0]
            connection=InternalConnection(address,guard,self.host,self.port)
            connection.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body).encode(),
                {'Content-Type':'application/json','X-Jarvis-Key':self.key,**(headers or {})})
            response=connection.getresponse();guard.remaining()
            raw=bytearray()
            while True:
                chunk=response.read1(16384);guard.remaining()
                if not chunk:break
                raw.extend(chunk)
                if len(raw)>1024*1024:raise LibraryError('library_response_limit',503)
            result=json.loads(raw)
            if not isinstance(result,dict):raise LibraryError('library_invalid_response',503)
            if response.status not in (200,202):
                code=result.get('error','library_unavailable')
                if not isinstance(code,str) or not code.isascii() or not 1<=len(code)<=80:
                    code='library_unavailable'
                raise LibraryError(code,response.status)
            return result
        except LibraryError:raise
        except (OSError,HTTPException,ValueError):raise LibraryError('library_unavailable',503) from None
        finally:
            guard.close()
            if response:response.close()
            if connection:connection.close()


class LibraryClient(RPC):
    def __init__(self,key_file,host='model-manager',port=8092):
        super().__init__(key_file,host,port,('model-manager','127.0.0.1'))
    def owner(self,owner):return hmac.new(self.key.encode(),owner.encode(),hashlib.sha256).hexdigest()
    def state(self,owner):return self.rpc('/state',headers={'X-Jarvis-Owner':self.owner(owner)})
    def create(self,owner,body):return self.rpc('/operations',body,{'X-Jarvis-Owner':self.owner(owner)})
    def cancel(self,owner,key):return self.rpc('/cancel',{'id':key},{'X-Jarvis-Owner':self.owner(owner)})
    def revoke(self,owner):
        try:return self.rpc('/revoke',{}, {'X-Jarvis-Owner':self.owner(owner)})
        except LibraryError:return {'cancelled':False,'confirmed':False}


class RuntimeClient(RPC):
    def __init__(self,key_file,manager_file,host='llama-runtime',port=8081):
        super().__init__(key_file,host,port,('llama-runtime','127.0.0.1'))
        self.activation=Path(manager_file).read_text(encoding='ascii').strip()
        if not 32<=len(self.activation)<=256 or not self.activation.isalnum():raise ValueError('library_activation_key')
    def status(self):return self.rpc('/control')
    def operation_id(self,owner,key):
        digest=hmac.new(self.activation.encode(),(owner+':'+key).encode(),hashlib.sha256).digest()
        return str(UUID(bytes=digest[:16],version=4))
    def activate(self,profile,key):return self.rpc('/activate',{'profile':profile,'operation_id':key},{'X-Jarvis-Manager-Key':self.activation})
