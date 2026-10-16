"""Synthetic A/B of omission representations; never changes production output."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_content_p0 import direct
from evaluate_current_turn import ROOT, RecordedRuntime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    seed = json.loads(args.report.read_text(encoding='utf-8'))
    if seed['kind'] != 'REAL GGUF / SEEDED OWNED SQLITE / CONTROLLED WEATHER / NOT DOCKER OR I7':
        raise ValueError('Sólo se admite el informe sintético de recuperación.')
    provider = RecordedRuntime(args.profile)
    if not provider.ready():
        raise RuntimeError('Perfil local no disponible.')
    report = {'code_sha': subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'seed_sha': seed['code_sha'], 'profile': provider.profile.summary(), 'completed': False,
              'kind': 'REAL GGUF / SYNTHETIC OMISSION FORMAT PROBE / NOT DOCKER OR I7', 'cases': []}
    for turn in seed['turns']:
        if turn['length_mode'] != 'manual' or turn['case'] not in ('expired-thanks', 'relative-local-date', 'new-task'):
            continue
        source = next(r for r in turn['model_requests'] if r['purpose'] == 'chat')
        case = {'id': turn['case'], 'conditions': []}
        report['cases'].append(case)
        for mode in ('annotation', 'empty-role'):
            payload = copy.deepcopy(source)
            if mode == 'empty-role':
                for message in payload['messages']:
                    if message['role'] == 'assistant' and message['content'].startswith('[Metadato del coordinador,'):
                        message['content'] = ''
            start, before = time.monotonic(), len(provider.requests)
            result = direct(provider, {'message': turn['message']}, payload)
            result.update(mode=mode, seconds=round(time.monotonic()-start, 4), model_requests=provider.requests[before:])
            case['conditions'].append(result)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps({'case': case['id'], 'mode': mode, 'status': result['status'], 'seconds': result['seconds']}), flush=True)
    report['completed'] = True
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
