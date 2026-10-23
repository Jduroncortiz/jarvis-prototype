"""Content-free controlled before/after cost probe; not a quality benchmark."""
import argparse
import json
from pathlib import Path
import sys
import time


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[1]/'src')
    p.add_argument('--revision',required=True)
    args=p.parse_args()
    sys.path.insert(0,str(args.source))
    from jarvis.core.adaptive import Resolver
    from jarvis.models.fake import FakeDeterministicProvider
    from jarvis.models.base import ModelResponse
    class Provider(FakeDeterministicProvider):
        def __init__(self):self.calls=[]
        def generate(self,request):
            self.calls.append(request.purpose)
            if request.purpose == 'revise':
                value={'goal':'general','tool':'search','arguments':{'query':'NASA Artemis','url':None,'engine':'bing'}}
            else:
                value={'verdict':'enough','reason':'supported','quotes':[{'source':0,'quote':'NASA announces Artemis.'}],'inference':'','next':None}
            return ModelResponse('controlled',json.dumps(value),250,40,'stop')
    actions=[]
    def execute(action,deadline):
        actions.append(action['tool'])
        if len(actions)==1:return {'found':[],'read':[],'errors':['duckduckgo:captcha']}
        return {'read':[{'url':'https://example.org/report','title':'Synthetic','text':'NASA announces Artemis.','status':'read','date':None}],
                'found':[],'errors':[]}
    provider=Provider()
    r=Resolver(provider,execute,lambda _:None,lambda:None,lambda _:None,
               {'steps':3,'queries':3,'inferences':3},'synthetic',time.monotonic()+10)
    started=time.monotonic()
    events=list(r.run('Find the NASA Artemis announcement',initial={'tool':'search',
        'arguments':{'query':'NASA Artemis','url':None,'engine':'duckduckgo'}}))
    print(json.dumps({'kind':'CONTROLLED PROVIDER/TOOLS, NOT GGUF/WEB/I7','declared_revision':args.revision,
        'calls':provider.calls,'counts':r.budget.counts,'protocol_prompt_tokens':sum(u['prompt_tokens'] for u in r.budget.usage),
        'protocol_completion_tokens':sum(u['completion_tokens'] for u in r.budget.usage),
        'seconds':round(time.monotonic()-started,6),'finish':events[-1]['resolution']['reason'],
        'quality':'not scored; scripted decisions are not semantic acceptance'},indent=2))


if __name__ == '__main__':main()
