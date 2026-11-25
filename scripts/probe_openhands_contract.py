#!/usr/bin/env python3
"""Read-only installed API probe. No conversation creation, pause or task run."""
import argparse
import hashlib
import json
from pathlib import Path
from jarvis.coding.openhands import OpenHands

REQUIRED={
    '/api/v1/app-conversations':{'get','post'},
    '/api/v1/app-conversations/start-tasks':{'get'},
    '/api/v1/conversation/{conversation_id}/events/search':{'get'},
    '/api/v1/sandboxes/{sandbox_id}/pause':{'post'},
    '/api/v1/settings':{'get'},
}


def probe(adapter):
    schema=adapter.request('GET','/openapi.json',max_bytes=2097152)
    missing={p:sorted(m-set(schema.get('paths',{}).get(p,{}))) for p,m in REQUIRED.items() if m-set(schema.get('paths',{}).get(p,{}))}
    models=schema.get('components',{}).get('schemas',{})
    start=models.get('AppConversationStartRequest',{}).get('properties',{})
    fields=['conversation_id','selected_repository','selected_branch','initial_message','public']
    absent=[field for field in fields if field not in start]
    return {'read_only':True,'compatible_surface':not missing and not absent,
            'missing_operations':missing,'missing_start_fields':absent,
            'openapi_sha256':hashlib.sha256(json.dumps(schema,sort_keys=True).encode()).hexdigest(),
            'scope':'API surface only; not execution, authentication, sandbox guard or billing acceptance'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--origin',required=True);p.add_argument('--key-file',required=True);p.add_argument('--ca');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=probe(OpenHands(a.origin,a.key_file,a.ca))
    with a.output.open('x') as f:json.dump(result,f,indent=2)
    a.output.chmod(0o600)
    raise SystemExit(0 if result['compatible_surface'] else 1)
