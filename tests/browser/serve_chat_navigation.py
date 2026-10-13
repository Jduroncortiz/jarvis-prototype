import tempfile
import time
from jarvis.auth import AuthStore
from jarvis.config import Settings
from jarvis.interfaces.http import make_server
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.models.base import ModelDelta
from jarvis.state import StateStore

class Provider(FakeDeterministicProvider):
    def stream(self, request):
        count = 20 if 'SLOW' in request.message else 3
        for n in range(count):
            time.sleep(.25)
            yield ModelDelta(f'fragmento {n}. '+(('Linea sintetica para comprobar el scroll.\n'*6) if 'LONG' in request.message else ''))
        yield ModelDelta(finish_reason='stop',prompt_tokens=10,completion_tokens=count)

class Tools:
    def query(self, plan, deadline):
        time.sleep(.4)
        found=[{'url':'https://example.org/','title':'Resultado sintetico'}]
        read=[] if 'FAIL' in plan['query'] else [{'url':'https://example.org/','title':'Cugnot' if 'IRRELEVANT' in plan['query'] else 'Fuente sintetica','text':'Ingeniero frances' if 'IRRELEVANT' in plan['query'] else 'Contenido sintetico de prueba','status':'read'}]
        return {'found':found,'read':read,'error':None}

with tempfile.TemporaryDirectory() as directory:
    auth=AuthStore(StateStore(directory));auth.bootstrap('admin','synthetic-test-password-2026')
    auth.create_user('alice','synthetic-test-password-2026')
    server=make_server(Settings('127.0.0.1',8093,'fake-test','test','ERROR',state_dir=directory,public_origin='http://127.0.0.1:8093'))
    server.coordinator._provider=server.sessions.provider=Provider()
    server.sessions.tools=Tools()
    owner=next(user['id'] for user in server.auth.users() if user['username']=='admin')
    repository=server.sessions.owned(owner)
    legacy=repository.create('Fuentes historicas')['id']
    repository.append(legacy,'user','Registro previo sin turno assistant',request_id='legacy-run')
    repository.evidence(legacy,'legacy-run',{'found':[], 'read':[{'url':'https://example.org/','title':'Fuente historica','text':'Contenido historico sintetico','status':'read'}], 'error':None})
    print('http://127.0.0.1:8093',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
