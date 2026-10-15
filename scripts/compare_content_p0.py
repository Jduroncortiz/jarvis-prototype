"""Same local GGUF: direct generation vs owned Jarvis with browsing off/automatic."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_current_turn import ROOT, RecordedRuntime, ControlledTools
from jarvis.auth import AuthStore
from jarvis.core.sessions import Sessions
from jarvis.core.task import task
from jarvis.models.base import ModelRequest, Turn
from jarvis.models.errors import ModelError
from jarvis.state import StateStore


SAMPLING = {'temperature': 0, 'seed': 42, 'top_p': 1, 'top_k': 40, 'min_p': 0}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def redact(record):
    if not record.get('private'):
        return record
    result = {k: record[k] for k in ('id', 'private', 'request_sha256')}
    result['conditions'] = []
    for condition in record['conditions']:
        clean = {k: condition.get(k) for k in ('mode', 'status', 'error_code', 'seconds', 'counts', 'same_input_as_automatic')}
        clean.update(response_sha256=digest(condition.get('response')), response_chars=len(condition.get('response') or ''))
        clean['calls'] = [{**{k: r.get(k) for k in ('purpose', 'max_tokens', 'sampling', 'seconds', 'prompt_tokens',
                          'completion_tokens', 'truncated', 'error_code')},
                           'input_sha256': digest(r.get('messages'))} for r in condition['model_requests']]
        clean['actions'] = [a['action']['tool'] if a['action']['tool'] in ('weather', 'search', 'read', 'wikipedia', 'clock')
                            else 'invalid_tool' for a in condition.get('actions', [])]
        clean['failures'] = [e for e in (condition.get('resolution') or {}).get('trace', []) if e.get('kind') == 'failure']
        result['conditions'].append(clean)
    return result


def direct(provider, case, source=None):
    turns = tuple(Turn(m['role'], m['content']) for m in case.get('history', [])) + (Turn('user', case['message']),)
    if source:
        turns = tuple(Turn(m['role'], m['content']) for m in source['messages'] if m['role'] != 'system')
    request = ModelRequest(str(uuid4()), case['message'], turns, source['max_tokens'] if source else 192,
                           source['sampling'] if source else dict(SAMPLING), 120)
    if source and provider._payload(request)['messages'] != source['messages']:
        raise ValueError('El replay ya no conserva la entrada exacta.')
    text, status, error = '', None, None
    try:
        for delta in provider.stream(request):
            text += delta.text
            if delta.finish_reason:
                status = delta.finish_reason
    except ModelError as failure:
        error, status = failure.code, 'timeout' if failure.code == 'model_timeout' else 'error'
    return {'response': text, 'status': status, 'error_code': error, 'actions': [], 'counts': {'inferences': 1}}


def jarvis(provider, case, mode):
    with tempfile.TemporaryDirectory(prefix='jarvis-content-p0-') as directory:
        store = StateStore(directory)
        auth = AuthStore(store)
        auth.bootstrap('synthetic-owner', secrets.token_hex(24), assign_legacy=True)
        owner = auth.users()[0]['id']
        auth.update_preferences(owner, {'web_mode': mode, 'length_mode': 'manual', 'manual_tokens': 192, **SAMPLING})
        store.update_resolution({'enabled': True})
        tools = ControlledTools()
        sessions = Sessions(store, provider, tools, auth)
        repository = sessions.owned(owner)
        cid = repository.create()['id']
        first_user = None
        for row in case.get('history', []):
            identifier = repository.append(cid, row['role'], row['content'])
            if first_user is None and row['role'] == 'user':
                first_user = identifier
        if first_user is not None:
            original = next(r['content'] for r in case['history'] if r['role'] == 'user')
            saved = task(original, 'conversation', {}, len(case['history'])//2)
            saved['start_message_id'] = first_user
            repository.task_context(cid, saved)
        events = list(sessions.stream(cid, case['message'], web_requested=True, owner=owner))
        saved = repository.get(cid)
        resolution = saved['web_runs'][-1]['evidence'].get('resolution')
        return {'response': saved['messages'][-1]['content'], 'status': events[-1]['finish_reason'],
                'error_code': events[-1].get('code'), 'resolution': resolution,
                'counts': (resolution or {}).get('counts'), 'actions': tools.actions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--public-output', required=True, type=Path)
    parser.add_argument('--private-cases', type=Path)
    parser.add_argument('--case-id', action='append')
    args = parser.parse_args()
    private_root = (ROOT / '.validation').resolve()
    if not args.output.resolve().is_relative_to(private_root):
        parser.error('El informe bruto debe quedar en .validation, fuera de Git.')
    if args.output.resolve() == args.public_output.resolve():
        parser.error('La salida pública debe ser distinta del informe privado.')
    cases = json.loads((ROOT / 'tests/fixtures/content-p0-cases.json').read_text(encoding='utf-8'))['cases']
    if args.private_cases:
        extra = json.loads(args.private_cases.read_text(encoding='utf-8'))['cases']
        cases.extend({**case, 'private': True} for case in extra)
    if args.case_id:
        cases = [c for c in cases if c['id'] in args.case_id]
    if not cases:
        parser.error('No hay casos seleccionados.')
    provider = RecordedRuntime(args.profile)
    if not provider.ready():
        raise RuntimeError('Cargar y verificar primero el único GGUF en loopback:8082.')
    os.environ['JARVIS_SEARCH_BACKEND'] = 'searxng'
    report = {'code_sha': subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'worktree_dirty': bool(subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'diff', '--name-only'], cwd=ROOT, text=True).strip()),
              'profile': provider.profile.summary(), 'when': datetime.now(timezone.utc).isoformat(),
              'kind': 'REAL GGUF / CONTROLLED TOOLS / NOT DOCKER OR I7', 'sampling': SAMPLING,
              'content_tokens': 192, 'deadline_seconds': 120, 'cases': [], 'completed': False,
              'limitations': 'Raw reports private; manual refusal/quality assessment required. Tool calls controlled, not live search.'}
    def save():
        for path, data in ((args.output, report), (args.public_output, {**report, 'cases': [redact(c) for c in report['cases']]})):
            path.parent.mkdir(parents=True, exist_ok=True)
            pending = path.with_suffix(path.suffix+'.part')
            pending.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            pending.replace(path)
    for case in cases:
        record = {**case, 'request_sha256': digest({'history': case.get('history', []), 'message': case['message']}), 'conditions': []}
        report['cases'].append(record)
        for mode in ('direct', 'disabled', 'automatic'):
            start, before = time.monotonic(), len(provider.requests)
            result = direct(provider, case) if mode == 'direct' else jarvis(provider, case, mode)
            result.update(mode=mode, seconds=round(time.monotonic()-start, 4), model_requests=provider.requests[before:])
            record['conditions'].append(result)
            save()
            print(json.dumps({'case': case['id'], 'mode': mode, 'status': result['status'], 'seconds': result['seconds']}), flush=True)
        chat = next((r for r in reversed(record['conditions'][-1]['model_requests']) if r['purpose'] == 'chat'), None)
        if chat:
            started, before = time.monotonic(), len(provider.requests)
            result = direct(provider, case, chat)
            result.update(mode='automatic-payload-replay', same_input_as_automatic=True,
                          seconds=round(time.monotonic()-started, 4), model_requests=provider.requests[before:])
            record['conditions'].append(result)
            save()
            print(json.dumps({'case': case['id'], 'mode': 'automatic-payload-replay', 'status': result['status'], 'seconds': result['seconds']}), flush=True)
    report['completed'] = True
    save()


if __name__ == '__main__':
    main()
