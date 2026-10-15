"""A/B the recorded synthetic expired-context failure against preserved reply positions."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_current_turn import ROOT, RecordedRuntime
from compare_content_p0 import direct
from jarvis.core.generation_context import generation_rows
from jarvis.models.base import ModelRequest, Turn


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    baseline = json.loads(args.report.read_text(encoding='utf-8'))
    turn = next(t for t in baseline['turns'] if t['conversation'] == 'weather-advice' and t['turn'] == 6)
    source = next(r for r in turn['model_requests'] if r['purpose'] == 'chat')
    messages = source['messages'][1:]
    if any(m['role'] != 'user' or m['content'].startswith('{') for m in messages):
        raise ValueError('Este replay requiere el fallo registrado de usuarios sin respuestas previas.')
    # Bind the captured user input to actual recorded IDs, searching backwards
    # so repeated text does not select an earlier turn accidentally.
    history, selected, end = turn['owned_user_history'], [], len(turn['owned_user_history'])
    for message in reversed(messages):
        index = next(n for n in range(end-1, -1, -1) if history[n]['text'] == message['content'])
        selected.append((index, history[index]))
        end = index
    rows, runs = [], []
    for index, quote in reversed(selected):
        rows.append({'id': quote['message_id'], 'role': 'user', 'content': quote['text']})
        if index == len(history)-1:
            continue
        prior = next(t for t in baseline['turns'] if t['conversation'] == 'weather-advice' and t['turn'] == index+1)
        # Weather derivation is recorded by tool/result or composition traces,
        # not inferred from model text. No unknown geographic identity is invented.
        weather = any(e.get('tool') == 'weather' or e.get('reason') == 'compose_with_evidence'
                      for e in prior['resolution']['trace'])
        if not weather:
            raise ValueError('La respuesta anterior no está vinculada a meteorología en la traza.')
        request_id = 'recorded-'+str(quote['message_id'])
        rows.append({'id': quote['message_id']+1, 'role': 'assistant', 'content': prior['response'],
                     'request_id': request_id, 'status': 'complete', 'finish_reason': prior['status']})
        runs.append({'request_id': request_id, 'evidence': {'data': {'kind': 'forecast'}}})
    composition = {'user_turns': [{'message_id': q['message_id'], 'text': q['text']} for _, q in reversed(selected)]}
    recovered, _, selection = generation_rows({'messages': rows, 'web_runs': runs}, composition, 'replay')
    provider = RecordedRuntime(args.profile)
    if not provider.ready():
        raise RuntimeError('Cargar primero el GGUF verificado en loopback:8082.')
    request = ModelRequest('replay', turn['message'], tuple(Turn(r['role'], r['content']) for r in recovered))
    fixed = {**source, 'messages': provider._payload(request)['messages']}
    report = {'code_sha': subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'baseline_sha': baseline['code_sha'], 'profile': provider.profile.summary(),
              'kind': 'REAL GGUF / RECORDED SYNTHETIC INPUT / NOT DOCKER OR I7',
              'limitations': 'New 120 s per replay; no planner. Reply history reconstructed from recorded synthetic responses/IDs and weather trace tags, not original SQLite or unknown private decisions.',
              'selection': selection, 'conditions': []}
    for mode, payload in (('captured-users-only', source), ('reply-positions-preserved', fixed)):
        before, started = len(provider.requests), time.monotonic()
        result = direct(provider, {'message': turn['message']}, payload)
        result.update(mode=mode, seconds=round(time.monotonic()-started, 4), model_requests=provider.requests[before:])
        report['conditions'].append(result)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'mode': mode, 'status': result['status'], 'seconds': result['seconds']}), flush=True)


if __name__ == '__main__':
    main()
