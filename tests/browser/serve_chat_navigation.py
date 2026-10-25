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
    def generate(self, request):
        if os.getenv('JARVIS_TEST_SEARCH_ORIGINS') == '1' and request.purpose in ('plan','context','evaluate'):
            import json
            from jarvis.models.base import ModelResponse
            if request.purpose=='evaluate':
                result={'verdict':'enough','reason':'supported','quotes':[{'source':0,'quote':'Contenido público controlado.'}],'inference':'','next':None}
            else:
                query='TIMEOUT' if 'TIMEOUT' in request.message else 'VALID' if 'VALID' in request.message else 'EMPTY'
                result={'goal':'general','tool':'search','arguments':{'query':query,'url':None,'engine':'bing'}}
                if request.purpose=='context': result['relation']='replace'
            return ModelResponse('controlled-origins',json.dumps(result),120,40,'stop')
        if os.getenv('JARVIS_TEST_PROGRESS') == '1' and request.purpose in ('plan', 'context'):
            import json
            from jarvis.models.base import ModelResponse
            result = {'goal': 'conversation', 'tool': 'clarify', 'arguments': {
                'field': 'servings', 'question': '¿Para cuántas personas quieres la receta?' if request.purpose == 'plan' else '¿Cuántos comensales habrá?'}}
            if request.purpose == 'context':
                result['relation'] = 'continue'
            return ModelResponse('controlled-progress', json.dumps(result), 100, 40, 'stop')
        if (os.getenv('JARVIS_TEST_INLINE') == '1' or os.getenv('JARVIS_TEST_TRANSPORT') == '1') and request.purpose in ('plan', 'context'):
            import json
            from jarvis.models.base import ModelResponse
            if os.getenv('JARVIS_TEST_TRANSPORT') == '1':time.sleep(9)
            result = {'goal': 'conversation', 'tool': 'answer', 'arguments': {}, 'delivery': 'compose',
                      'response': None}
            if request.purpose == 'context':
                result['relation'] = 'continue'
            return ModelResponse('controlled-inline', json.dumps(result), 100, 40, 'stop')
        if os.getenv('JARVIS_TEST_CHOICES') == '1' and request.purpose == 'context':
            from jarvis.models.base import ModelResponse
            return ModelResponse('controlled-invalid-json', 'not JSON', 100, 20, 'stop')
        if os.getenv('JARVIS_TEST_ADAPTIVE') == '1' and request.purpose in ('plan','revise','evaluate'):
            import json
            from jarvis.models.base import ModelResponse
            action={'tool':'search','arguments':{'query':'IRRELEVANT NASA Artemis','url':None}}
            result={'goal':'general',**action}
            if request.purpose == 'evaluate':
                wrong='Cugnot' in request.message and 'Contenido sintetico de prueba NASA Artemis' not in request.message
                result={'verdict':'retry' if wrong else 'enough','reason':'irrelevant' if wrong else 'supported',
                        'quotes':[] if wrong else [{'source':1,'quote':'Contenido sintetico de prueba NASA Artemis'}],
                        'inference':'','next':{'tool':'search','arguments':{'query':'NASA Artemis','url':None}} if wrong else None}
            return ModelResponse('controlled-fixture',json.dumps(result),200,50,'stop')
        return super().generate(request)

    def stream(self, request):
        if os.getenv('JARVIS_TEST_VOICE_PERF') == '1':
            from jarvis.i18n import RESPONSE_LANGUAGE
            sentences = (['The sea is calm today.', 'No rain has been confirmed.', 'The minimum is seven degrees Celsius.', 'The year ahead remains uncertain.']
                         if RESPONSE_LANGUAGE.get() == 'en' else
                         ['El mar está tranquilo.', 'No se ha confirmado lluvia.', 'La mínima es de siete grados Celsius.', 'El año próximo sigue siendo incierto.'])
            for sentence in sentences:
                time.sleep(1.5)
                yield ModelDelta(sentence+' ')
            yield ModelDelta(finish_reason='stop',prompt_tokens=100,completion_tokens=48)
            return
        if os.getenv('JARVIS_TEST_LENGTH') == '1':
            continuation = request.message.startswith('Continúa exactamente')
            yield ModelDelta(' despacio.' if continuation else 'El mar respira')
            yield ModelDelta(finish_reason='stop' if continuation else 'length', prompt_tokens=100,
                             completion_tokens=10 if continuation else min(512, request.max_tokens))
            return
        if os.getenv('JARVIS_TEST_INLINE') == '1':
            yield ModelDelta('Mañana hará frío. El año próximo habrá otro cuento. ¡No se ha confirmado lluvia!')
            yield ModelDelta(finish_reason='stop', prompt_tokens=100, completion_tokens=40)
            return
        count = 45 if os.getenv('JARVIS_TEST_TRANSPORT') == '1' else 20 if 'SLOW' in request.message else 3
        for n in range(count):
            time.sleep(.25)
            yield ModelDelta(f'fragmento {n}. '+(('Linea sintetica para comprobar el scroll.\n'*6) if 'LONG' in request.message else ''))
        yield ModelDelta(finish_reason='stop',prompt_tokens=10,completion_tokens=count)

class Tools:
    def query(self, plan, deadline, request_id=None, owner=None):
        time.sleep(.4)
        url=plan.get('url') or ('https://example.org/cugnot' if 'IRRELEVANT' in plan['query'] else 'https://example.org/nasa')
        found=[{'url':url,'title':'Resultado sintetico'}]
        read=[] if 'FAIL' in plan['query'] else [{'url':url,'title':'Cugnot' if 'IRRELEVANT' in plan['query'] else 'Fuente sintetica','text':'Ingeniero frances' if 'IRRELEVANT' in plan['query'] else 'Contenido sintetico de prueba '+plan['query'],'status':'read','method':'fixture','fetched_at':'2026-10-14T00:00:00Z'}]
        return {'found':found,'read':read,'error':None,'tool_seconds':.4,'search_seconds':.1,'read_seconds':.3,
                'errors':['bing:captcha'] if 'PARTIAL' in plan['query'] else [],'partial':'PARTIAL' in plan['query']}

    def execute(self, plan, deadline, request_id, owner, place_id=None):
        if os.getenv('JARVIS_TEST_SEARCH_ORIGINS') == '1':
            time.sleep(.5)
            if plan['arguments'].get('query')=='TIMEOUT':
                from jarvis.models.errors import ModelTimeout
                raise ModelTimeout('Controlled coordinator deadline')
            if plan['arguments'].get('query')=='VALID':
                return {'found':[{'url':'https://example.org/public','title':'Fuente pública'}],
                        'read':[{'url':'https://example.org/public','title':'Fuente pública','text':'Contenido público controlado.',
                                 'status':'read'}],'errors':[]}
            return {'found':[],'read':[],'errors':[plan['arguments'].get('engine','bing')+':captcha']}
        if os.getenv('JARVIS_TEST_CHOICES') == '1' and plan['tool'] == 'weather':
            if place_id is None:
                from test_place_clarifications import OPTIONS
                return {'state':'clarification','reply':'¿Qué ubicación?','choices':OPTIONS,'found':[],'read':[],'sources':[]}
            from test_task_continuity import forecast
            result = forecast(plan['arguments'])
            result['reply'] = 'Mañana hará frío en Lovaina, Bélgica. Mínima de siete grados. No se ha confirmado lluvia. El año próximo no está incluido.'
            return result
        if plan['tool'] != 'weather':
            return self.query({'tool':plan['tool'],**plan['arguments']},deadline,request_id,owner)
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
    library_manager=None
    if os.getenv('JARVIS_TEST_LIBRARY') == '1':
        import hashlib,json,threading
        from pathlib import Path
        from uuid import uuid4
        from dataclasses import asdict
        from unittest.mock import patch
        from jarvis.model_library.manager import Manager
        from jarvis.model_library.service import Server
        from jarvis.model_library.client import LibraryClient
        from jarvis.models.profiles import load_profile
        from test_model_library import Runtime,Network,TEMPLATE
        root=Path(directory);models=root/'models';models.mkdir();store=str(uuid4())
        (models/'.jarvis-model-store.json').write_text(json.dumps({'version':1,'store_id':store}))
        vetted=asdict(load_profile());vetted['template_sha256']=hashlib.sha256(TEMPLATE.encode()).hexdigest()
        manifest=root/'test-vetted.json';manifest.write_text(json.dumps({'version':1,'profiles':[vetted]}))
        patch('jarvis.model_library.gguf.PROFILE_PATH',manifest).start()
        class LibraryNetwork(Network):
            def transfer(self,url,output,maximum,deadline,cancel,progress,exact):
                if os.getenv('JARVIS_TEST_LIBRARY_SLOW')=='1':
                    self.started.set()
                    for _ in range(30):cancel.check();cancel.event.wait(.1)
                return super().transfer(url,output,maximum,deadline,cancel,progress,exact)
        network=LibraryNetwork();network.slow=True
        library_manager=Manager(models,root/'registry',store,Runtime(),network,mount_check=lambda p:True)
        keyfile=root/'library-key';keyfile.write_text('d'*64)
        library_server=Server(('127.0.0.1',0),library_manager,'d'*64)
        library_thread=threading.Thread(target=library_server.serve_forever,daemon=True);library_thread.start()
        server.library=LibraryClient(keyfile,'127.0.0.1',library_server.server_port)
    if os.getenv('JARVIS_TEST_RECOGNITION') == '1':
        from jarvis.recognition.base import Transcript, RecognitionError
        class RecognitionFixture:
            def transcribe(self, audio, deadline, check, cancelled):
                for _ in range(10):
                    check()
                    if cancelled.wait(.02):
                        raise RecognitionError('recognition_cancelled',409)
                text='Inventa dos versos sobre el mar. No siete, sino dos.' if os.getenv('JARVIS_TEST_CONTINUOUS') == '1' else 'Mañana hará frío en Lovaina. No ocho, sino dos.'
                return Transcript(text,.2,len(audio)/32000)
        server.recognition.provider=RecognitionFixture()
    if os.getenv('JARVIS_TEST_VOICE') == '1':
        import io
        import wave
        from jarvis.voice.base import Audio, VoiceError
        class SpeechFixture:
            def synthesize(self, text, deadline, check, cancelled):
                for _ in range(20):
                    check()
                    if cancelled.wait(.02):
                        raise VoiceError('voice_cancelled', 409)
                buffer = io.BytesIO()
                with wave.open(buffer, 'wb') as wav:
                    wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(22050)
                    wav.writeframes(b'\x01\x00'*int(22050*(.5 if os.getenv('JARVIS_TEST_CONTINUOUS') == '1' else 10)))
                return Audio(buffer.getvalue(), .4, .5 if os.getenv('JARVIS_TEST_CONTINUOUS') == '1' else 10)
        server.voice.provider=SpeechFixture()
        server.voice.english=server.voice.provider  # Explicit synthetic language-neutral audio fixture.
    if os.getenv('JARVIS_TEST_REAL_PIPER_DIR'):
        from pathlib import Path
        from jarvis.voice.piper import Piper
        import json
        root=Path(__file__).resolve().parents[2]
        voices=Path(os.environ['JARVIS_TEST_REAL_PIPER_DIR']).resolve()
        if not voices.is_relative_to(root/'.validation'):raise ValueError('Test voices must be inside .validation')
        server.voice.provider=Piper(voices)
        server.voice.english=Piper(voices,json.loads((root/'config/voice-en.json').read_text(encoding='utf-8')))
    if any(os.getenv(name)=='1' for name in ('JARVIS_TEST_ADAPTIVE','JARVIS_TEST_PROGRESS','JARVIS_TEST_TRANSPORT','JARVIS_TEST_SEARCH_ORIGINS')):
        server.store.update_resolution({'enabled':True})
    owner=next(user['id'] for user in server.auth.users() if user['username']=='admin')
    repository=server.sessions.owned(owner)
    legacy=repository.create('Fuentes historicas')['id']
    repository.append(legacy,'user','Registro previo sin turno assistant',request_id='legacy-run')
    repository.evidence(legacy,'legacy-run',{'found':[], 'read':[{'url':'https://example.org/','title':'Fuente historica','text':'Contenido historico sintetico','status':'read'}], 'error':None})
    print('http://127.0.0.1:8093',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.server_close()
        if library_manager:
            library_server.shutdown();library_thread.join(3);library_server.server_close();library_manager.close()
