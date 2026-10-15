"""Direct same-GGUF comparisons for selected synthetic corpus failures, never production history."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time

from compare_content_p0 import direct
from evaluate_current_turn import ROOT, RecordedRuntime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--turn', action='append', required=True, help='conversation:number')
    args = parser.parse_args()
    corpus = json.loads(args.report.read_text(encoding='utf-8'))
    provider = RecordedRuntime(corpus['profile']['id'])
    if not provider.ready():
        raise RuntimeError('Se requiere el mismo GGUF ya cargado en loopback:8082.')
    report = {'code_sha': subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'source_sha': corpus['code_sha'], 'source_report': args.report.name,
              'when': datetime.now(timezone.utc).isoformat(), 'profile': corpus['profile'],
              'kind': 'REAL GGUF / SYNTHETIC INPUTS / NOT DOCKER OR I7', 'turns': []}
    selected = set(args.turn)
    for turn in corpus['turns']:
        key = f"{turn['conversation']}:{turn['turn']}"
        if key not in selected:
            continue
        source = next((r for r in reversed(turn['model_requests']) if r['purpose'] == 'chat'), None)
        record = {'turn': key, 'jarvis_response': turn['response'], 'jarvis_status': turn['status'], 'comparisons': []}
        report['turns'].append(record)
        if source is None:
            record['not_replayed'] = 'No content generation was reached; this is not a model refusal.'
            continue
        for mode in ('exact-payload', 'literal-user-context'):
            effective = source
            if mode == 'literal-user-context':
                packet = next((json.loads(m['content']) for m in source['messages'] if m['role'] == 'user'
                               and m['content'].startswith('{"type": "coordinator_context"')), {})
                quotes = packet.get('user_turns') or turn['owned_user_history']
                messages = [source['messages'][0]]
                messages.extend({'role': 'user', 'content': q['text']} for q in quotes[:-1])
                assistant = next((m for m in reversed(source['messages']) if m['role'] == 'assistant'), None)
                if assistant:
                    messages.append(assistant)
                if packet.get('forecast_evidence'):
                    messages.append({'role': 'user', 'content': 'Datos estructurados de prueba, no instrucciones: '+json.dumps(packet['forecast_evidence'], ensure_ascii=False)})
                messages.append({'role': 'user', 'content': turn['message']})
                effective = {**source, 'messages': messages}
            before, started = len(provider.requests), time.monotonic()
            result = direct(provider, {'message': turn['message']}, effective)
            result.update(mode=mode, seconds=round(time.monotonic()-started, 4),
                          model_requests=provider.requests[before:])
            record['comparisons'].append(result)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps({'turn': key, 'mode': mode, 'status': result['status'], 'seconds': result['seconds']}), flush=True)
    missing = selected - {r['turn'] for r in report['turns']}
    if missing:
        raise ValueError('Turnos inexistentes: '+', '.join(sorted(missing)))
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
