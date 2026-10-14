import tempfile
import time
import os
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
    def query(self, plan, deadline, request_id=None, owner=None):
        time.sleep(.4)
        url=plan.get('url') or 'https://example.org/'
        found=[{'url':url,'title':'Resultado sintetico'}]
        read=[] if 'FAIL' in plan['query'] else [{'url':url,'title':'Cugnot' if 'IRRELEVANT' in plan['query'] else 'Fuente sintetica','text':'Ingeniero frances' if 'IRRELEVANT' in plan['query'] else 'Contenido sintetico de prueba '+plan['query'],'status':'read','method':'fixture','fetched_at':'2026-10-14T00:00:00Z'}]
        return {'found':found,'read':read,'error':None,'tool_seconds':.4,'search_seconds':.1,'read_seconds':.3,
                'errors':['bing:captcha'] if 'PARTIAL' in plan['query'] else [],'partial':'PARTIAL' in plan['query']}

    def execute(self, plan, deadline, request_id, owner):
        time.sleep(.2)
        args=plan['arguments']
        if not args['location']:
            return {'state':'clarification','reply':'Indica ciudad y pais.','found':[],'read':[],'sources':[]}
        if args['location']=='Santiago':
            return {'state':'clarification','reply':'Indica pais: Chile o Republica Dominicana.','found':[],'read':[],
                    'sources':[],'choices':[{'name':'Santiago','country':'Chile'},{'name':'Santiago','country':'Republica Dominicana'}]}
        date='2026-10-16' if args['day_offset']==2 else '2026-10-15'
        return {'tool':'weather','state':'api_data','reply':f'Prevision sintetica Bruselas {date}: minima 7 grados C; maxima 14 grados C; precipitacion 50 %; viento 18 km/h.',
                'found':[],'read':[],'error':None,'weather_location':'Bruselas, BE','tool_seconds':.2,
                'sources':[{'url':'https://api.open-meteo.com/v1/forecast','title':'Open-Meteo (fixture)',
                            'status':'api_data','date':date,'fetched_at':'2026-10-14T00:00:00Z'}]}

    def cancel(self, request_id, owner):
        pass

with tempfile.TemporaryDirectory() as directory:
    os.environ['JARVIS_SEARCH_BACKEND'] = 'searxng'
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
