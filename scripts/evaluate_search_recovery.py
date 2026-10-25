"""Explicit synthetic GGUF probe, disposable state and controlled tools only."""
import argparse
import json
import os
import hashlib
import platform
import socket
from pathlib import Path
import secrets
import subprocess
import tempfile
import time

from evaluate_current_turn import RecordedRuntime
from jarvis.auth import AuthStore
from jarvis.core.sessions import Sessions
from jarvis.models.profiles import load_profile, verify_artifact
from jarvis.state import StateStore


class SyntheticRuntime(RecordedRuntime):
    """Opt-in evidence for the fixed public inputs below, never a production logger."""
    def generate(self, request):
        result = super().generate(request)
        if request.purpose in ('plan', 'context', 'revise', 'evaluate'):
            from jarvis.core.adaptive import strict_json, diagnostic_proposal
            try:
                proposed = strict_json(result.text)
                self.requests[-1]['structured_decision'] = proposed
                self.requests[-1]['private_diagnostic_shape'] = diagnostic_proposal(proposed)
            except ValueError as error:
                self.requests[-1]['format_error'] = getattr(error, 'reason', 'json_invalid')
        return result


class Tools:
    def __init__(self, success, insufficient=False, constrained_language=None):
        self.actions,self.success,self.insufficient=[],success,insufficient
        self.language=constrained_language
    def execute(self, action, deadline, request_id, owner):
        self.actions.append(action)
        engine=action['arguments'].get('engine','both')
        if not self.success or (len(self.actions)==1 and engine!='both'):
            names=['bing','duckduckgo'] if engine=='both' else [engine]
            return {'found':[],'read':[],'errors':[name+':captcha' for name in names]}
        if self.insufficient:
            return {'found':[{'url':'https://example.org/museum','title':'Museum hours'}],
                    'read':[{'url':'https://example.org/museum','title':'Museum hours',
                             'text':'The museum opens at nine and closes at five. Admission tickets are sold at the entrance.',
                             'status':'read'}],'errors':[]}
        if self.language:
            url='https://docs.python.org/'+('es/' if self.language=='es' else '')+'2.7/'
            text=('El manual oficial de Python 2.7 en español documenta el lenguaje Python 2.7. No corresponde a Python 3.'
                  if self.language=='es' else
                  'The official Python 2.7 reference manual in English documents Python 2.7, not Python 3.')
            return {'found':[{'url':url,'title':'Python 2.7 manual'}],
                    'read':[{'url':url,'title':'Python 2.7 manual','text':text,'status':'read'}],'errors':[]}
        return {'found':[{'url':'https://docs.python.org/3/','title':'Python documentation'}],
                'read':[{'url':'https://docs.python.org/3/','title':'Python documentation',
                         'text':'The official Python documentation includes a tutorial, a library reference and a language reference.',
                         'status':'read'}],'errors':[]}
    def cancel(self,*args): pass


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--profile',choices=('qwen2.5-1.5b-instruct-q4_k_m','qwen35-4b-hauhaucs-q4km'),required=True)
    parser.add_argument('--include-insufficient',action='store_true',help='Also test readable but irrelevant evidence.')
    parser.add_argument('--include-constraints',action='store_true',help='Also run the fixed ES/EN anteposed restrictions.')
    parser.add_argument('--available-only',action='store_true',help='Repeat positive cases without the blocked scenarios.')
    args=parser.parse_args()
    if args.output.exists(): raise ValueError('Keep previous evidence; choose a new output.')
    with socket.socket() as endpoint:
        endpoint.settimeout(.2)
        if endpoint.connect_ex(('127.0.0.1',8082))==0:
            raise ValueError('Loopback8082 is occupied; never attach to an existing runtime.')
    profile=load_profile(args.profile)
    model=(args.models/profile.model_file).resolve()
    verify_artifact(model,profile.model_bytes,profile.model_sha256)
    command=profile.runtime_command(model,4)
    command[0]=str(args.binary.resolve())
    report={'profile':profile.summary(),'model_sha256':profile.model_sha256,
            'machine':platform.platform(),'binary_sha256':hashlib.sha256(args.binary.read_bytes()).hexdigest(),
            'kind':'LOCAL REAL GGUF / CONTROLLED TOOLS / SYNTHETIC OWNED SQLITE / NOT I7',
            'source_hashes':{name:hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in (
                'src/jarvis/core/adaptive.py','src/jarvis/core/decision_schema.py','src/jarvis/core/web_resolution.py',
                'src/jarvis/core/request_frame.py')},
            'length_mode':'manual','max_tokens':192,'turns':[],'completed':False}
    os.environ['JARVIS_SEARCH_BACKEND']='searxng'
    def save():
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with tempfile.TemporaryFile() as logs:
        child=subprocess.Popen(command,stdout=logs,stderr=subprocess.STDOUT)
        try:
            provider=SyntheticRuntime(profile.id)
            until=time.monotonic()+90
            while not provider.ready():
                if child.poll() is not None or time.monotonic()>until: raise RuntimeError('Runtime unavailable')
                time.sleep(.2)
            scenarios=[
                ('es','Hola','Me gustaría que me dieras un enlace al manual oficial de Python.'),
                ('en','Hello','I would like you to give me a link to the official Python manual.')]
            if args.include_constraints:
                scenarios.extend([
                    ('es','Hola','Solo de Python 2.7 y en español. Dame un enlace al manual oficial.'),
                    ('en','Hello','For Python 2.7 only, in English. Give me a link to the official manual.')])
            for language,greeting,request in scenarios:
                constrained='2.7' in request
                cases=('available',) if args.available_only else ('blocked','available',*(['insufficient'] if args.include_insufficient else []))
                for case in cases:
                    success=case!='blocked'
                    with tempfile.TemporaryDirectory() as directory:
                        store=StateStore(directory);auth=AuthStore(store)
                        auth.bootstrap('synthetic-owner',secrets.token_hex(24),assign_legacy=True)
                        owner=auth.users()[0]['id'];auth.languages(owner,{'ui':language,'response':language})
                        auth.update_preferences(owner,{'web_mode':'automatic','length_mode':'manual','manual_tokens':192})
                        store.update_resolution({'enabled':True})
                        tools=Tools(success,case=='insufficient',language if constrained else None)
                        sessions=Sessions(store,provider,tools,auth)
                        cid=sessions.owned(owner).create()['id']
                        for phase,message in (('greeting',greeting),('resource_request',request)):
                            started=time.monotonic();before=len(provider.requests);actions=len(tools.actions)
                            events=list(sessions.stream(cid,message,owner=owner))
                            doc=sessions.owned(owner).get(cid)
                            row={'language':language,'source_available':success,'source_case':case,
                                 'scenario':'anteposed' if constrained else 'original','phase':phase,'message':message,
                                 'expected_url':('https://docs.python.org/'+('es/' if language=='es' else '')+'2.7/') if constrained else 'https://docs.python.org/3/',
                                 'response':doc['messages'][-1]['content'],'terminal':events[-1],
                                 'seconds':round(time.monotonic()-started,4),
                                 'model_requests':provider.requests[before:], 'actions':tools.actions[actions:],
                                 'evidence':doc['web_runs'][-1]['evidence'],'manual_quality':'not_scored'}
                            report['turns'].append(row);save()
                            print(json.dumps({'profile':profile.id,'phase':phase,'language':language,'source_available':success,'source_case':case,
                                              'seconds':row['seconds'],'finish_reason':events[-1]['finish_reason'],
                                              'model_calls':[r['purpose'] for r in row['model_requests']]}),flush=True)
                        # Reload from SQLite rather than carrying a live resolver.
                        assert Sessions(StateStore(directory),provider,tools,AuthStore(StateStore(directory))).owned(owner).get(cid)['messages']==doc['messages']
            report['completed']=True
            report['resource_errors']=sum(t['terminal']['finish_reason']!='stop' for t in report['turns'] if t['phase']=='resource_request')
            report['acceptance_failures']=[]
            for row in report['turns']:
                if row['phase']!='resource_request':continue
                used=row['evidence'].get('relevant',[])
                passed=(row['terminal']['finish_reason']=='stop' and any(s.get('url')==row['expected_url'] for s in used)) if row['source_case']=='available' else (
                    row['terminal']['finish_reason']=='error' and not used and '[[1]]' not in row['response'])
                if row['scenario']=='anteposed' and row['source_case']=='available':
                    restrictions=('Python 2.7','español','Solo') if row['language']=='es' else ('Python 2.7','English','only')
                    row['query_preservation']=bool(row['actions']) and all(
                        all(term in action['arguments'].get('query','') for term in restrictions) for action in row['actions'])
                    passed=passed and row['query_preservation']
                row['controlled_acceptance']=passed
                if not passed:report['acceptance_failures'].append({'language':row['language'],'source_case':row['source_case']})
            save()
        finally:
            if child.poll() is None: child.kill()
            child.wait()
    if report['acceptance_failures']: raise SystemExit(1)


if __name__=='__main__': main()
