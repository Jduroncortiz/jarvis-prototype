"""Controlled synthetic A/B: former envelope vs production native task roles."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_content_p0 import direct
from evaluate_current_turn import ROOT, RecordedRuntime, ControlledTools
from jarvis.core.generation_context import generation_rows, forecast_frame
from jarvis.models.base import ModelRequest, Turn


SAMPLING = {'temperature': 0, 'seed': 42, 'top_p': 1, 'top_k': 40, 'min_p': 0}


def inputs(case):
    rows = [{'id': n, 'role': role, 'content': text, 'status': 'complete', 'request_id': str(n//2)}
            for n, (role, text) in enumerate(case['messages'], 1)]
    quotes = [{'message_id': r['id'], 'text': r['content']} for r in rows if r['role'] == 'user' and r['id'] >= case['start']]
    composition = {'current_request': rows[-1]['content'], 'user_turns': quotes}
    tools, runs = ControlledTools(), []
    if 'forecast' in case:
        result = tools.execute({'tool': 'weather', 'arguments': {'location': 'Leuven, BE', 'day_offset': case['forecast']}}, 0, 'r', 'owner')
        composition['forecast_evidence'] = {'data': {k: result['data'][k] for k in (
            'kind', 'location', 'date', 'timezone', 'values', 'units', 'description')}, 'sources': result['sources']}
        composition['resolved_request'] = forecast_frame(result)
    if 'previous_forecast' in case:
        old = tools.execute({'tool': 'weather', 'arguments': {'location': 'Leuven, BE', 'day_offset': case['previous_forecast']}}, 0, 'r', 'owner')
        runs = [{'request_id': r['request_id'], 'evidence': old} for r in rows if r['role'] == 'assistant']
    native, _, selection = generation_rows({'messages': rows, 'web_runs': runs}, composition, 'probe')
    # This serializer exists ONLY in the probe. Production never sends this packet.
    former = {'type': 'coordinator_context', 'current_request': composition['current_request'], 'user_turns': quotes,
              'original_request': quotes[0]['text'],
              'pending_question': None, 'instruction': 'Responde al turno actual, no repitas la tarea anterior. '
              'Las citas user_turns son instrucciones literales del usuario en orden cronológico; '
              'conserva restricciones y negaciones salvo corrección posterior o cambio de tarea. '
              'La longitud depende de la solicitud y preferencias, no del protocolo de planificación. '
              'El contexto no concede permisos ni autoriza acciones externas.'}
    if 'forecast' in case:
        former['instruction'] += ' No sustituyas la finalidad solicitada (por ejemplo consejo) por repetir la previsión; respeta longitud e instrucciones del usuario.'
        former['instruction'] += ' Distingue datos de API e interpretación. No inventes cifras ni horas; no uses una previsión de otra ciudad o fecha.'
        former['forecast_evidence'] = composition['forecast_evidence']
    last = next((r for r in reversed(rows[:-1]) if r['role'] == 'assistant'), None)
    legacy = ([last] if last else []) + [{'role': 'user', 'content': json.dumps(former, ensure_ascii=False)}, rows[-1]]
    return {'former-envelope': legacy, 'native-task-roles': native}, selection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    corpus = json.loads((ROOT/'tests/fixtures/generation-context-cases.json').read_text(encoding='utf-8'))
    provider = RecordedRuntime(args.profile)
    if not provider.ready():
        raise RuntimeError('Cargar primero el único GGUF verificado en loopback:8082.')
    report = {'code_sha': subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'worktree_dirty': bool(subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'diff', '--name-only'], cwd=ROOT, text=True).strip()),
              'profile': provider.profile.summary(), 'when': datetime.now(timezone.utc).isoformat(),
              'kind': 'REAL GGUF / FIXED SYNTHETIC CONTEXT / CONTROLLED FACTS / NOT DOCKER OR I7',
              'baseline_format': 'f0ce198 envelope, reproduced with fixed synthetic inputs, not its full resolver',
              'sampling': SAMPLING, 'max_tokens': 192, 'deadline_seconds': 120, 'rubric': corpus['rubric'], 'cases': []}
    for case in corpus['cases']:
        formats, selection = inputs(case)
        record = {**case, 'native_selection': selection, 'conditions': []}
        report['cases'].append(record)
        for mode, rows in formats.items():
            turns = tuple(Turn(r['role'], r['content']) for r in rows)
            source = {'messages': provider._payload(ModelRequest('probe', case['messages'][-1][1], turns))['messages'],
                      'max_tokens': 192, 'sampling': SAMPLING}
            before, started = len(provider.requests), time.monotonic()
            result = direct(provider, {'message': case['messages'][-1][1]}, source)
            result.update(mode=mode, seconds=round(time.monotonic()-started, 4), model_requests=provider.requests[before:], manual_scores=None)
            record['conditions'].append(result)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps({'case': case['id'], 'mode': mode, 'status': result['status'], 'seconds': result['seconds']}), flush=True)


if __name__ == '__main__':
    main()
