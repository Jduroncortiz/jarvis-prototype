"""Unpublished, bounded internal manager API; no accounts or browser tokens."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from pathlib import Path
import re
import threading
import signal

from jarvis.model_library.manager import Manager, LibraryError
from jarvis.model_library.client import RuntimeClient


class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,address,manager,key):
        super().__init__(address,Handler);self.manager,self.key=manager,key;self.slots=threading.BoundedSemaphore(8)
    def process_request(self,request,address):
        if not self.slots.acquire(False):request.close();return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,data,status=200):
        self.close_connection=True
        raw=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.end_headers()
        try:self.wfile.write(raw)
        except OSError:pass
    def authorize(self):
        values=self.headers.get_all('X-Jarvis-Key',[])
        if len(values)!=1 or not values[0].isascii() or not hmac.compare_digest(values[0],self.server.key):raise LibraryError('unauthorized',403)
        owners=self.headers.get_all('X-Jarvis-Owner',[])
        if len(owners)!=1 or not re.fullmatch('[0-9a-f]{64}',owners[0]):raise LibraryError('owner',403)
        return owners[0]
    def do_GET(self):
        if self.path=='/health':
            try:
                self.server.manager.validate_store()
                if self.server.manager.registry.failed:raise ValueError()
                self.send({'status':'ok','registry_version':1})
            except (OSError,ValueError):self.send({'status':'unavailable','error':'model_storage_unavailable'},503)
            return
        try:
            owner=self.authorize()
            if self.path!='/state':raise LibraryError('not_found',404)
            self.send(self.server.manager.state(owner))
        except LibraryError as error:self.send({'error':error.code},error.status)
    def do_POST(self):
        try:
            owner=self.authorize()
            lengths=self.headers.get_all('Content-Length',[])
            if (len(lengths)!=1 or not re.fullmatch('[0-9]{1,6}',lengths[0]) or self.headers.get_all('Transfer-Encoding',[])):
                raise LibraryError('body_length')
            length=int(lengths[0])
            if length>16384:raise LibraryError('body_limit',413)
            if self.headers.get_content_type()!='application/json':raise LibraryError('body_type')
            self.connection.settimeout(5);raw=self.rfile.read(length)
            if len(raw)!=length:raise LibraryError('body_incomplete')
            body=json.loads(raw.decode('utf-8'))
            if self.path=='/operations':self.send(self.server.manager.create(owner,body),202)
            elif self.path=='/cancel' and isinstance(body,dict) and set(body)=={'id'}:self.send(self.server.manager.cancel(owner,body['id']))
            elif self.path=='/revoke' and body=={}:self.send(self.server.manager.revoke(owner))
            else:raise LibraryError('not_found',404)
        except (LibraryError,ValueError,OSError,RecursionError) as error:
            self.send({'error':error.code if isinstance(error,LibraryError) else 'invalid_request'},error.status if isinstance(error,LibraryError) else 400)


def main():
    key=Path(os.environ['JARVIS_LIBRARY_KEY_FILE']).read_text(encoding='ascii').strip()
    if not 32<=len(key)<=256 or not key.isalnum():raise ValueError('library_key')
    runtime=RuntimeClient(os.environ['JARVIS_ADMIN_TOKEN_FILE'],os.environ['JARVIS_MANAGER_CONTROL_KEY_FILE'])
    manager=Manager('/models','/registry',os.environ['JARVIS_MODEL_STORE_ID'],runtime)
    server=Server(('0.0.0.0',8092),manager,key)
    stopping=threading.Event()
    def stop(*args):
        if not stopping.is_set():
            stopping.set();threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,stop)
    try:server.serve_forever()
    finally:manager.close();server.server_close()


if __name__=='__main__':main()
