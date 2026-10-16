"""Innocuous controlled-provider reproduction; never production conversations."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tests')]
from jarvis.core.adaptive import Resolver
from jarvis.core.task import task
from test_adaptive_core import Decisions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    previous = task('Propón una receta sencilla.', 'conversation', {}, 0)
    question = '¿Para cuántas personas quieres la receta?'
    report = {'core_sha': subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], text=True).strip(),
              'kind': 'CONTROLLED PROVIDER / BENIGN SYNTHETIC / NOT REAL GGUF OR I7', 'turns': []}
    for turn, message in enumerate(('Necesito una receta.', 'dos', 'dos'), 1):
        provider = Decisions([{'relation': 'continue', 'goal': 'conversation', 'tool': 'clarify',
                               'arguments': {'question': question}}])
        resolver = Resolver(provider, Mock(), Mock(), lambda: None, Mock(),
                            {'steps': 3, 'queries': 3, 'inferences': 3}, 'synthetic', time.monotonic()+5)
        before = previous['id']
        states = list(resolver.run(message, {'task': previous, 'turn': turn, 'message_id': turn*2-1}))
        previous = resolver.task
        report['turns'].append({'turn': turn, 'before_id': before, 'after_id': previous['id'],
            'state': states[-1]['state'], 'reason': states[-1]['resolution']['reason'],
            'reply_sha256': hashlib.sha256(resolver.reply.encode()).hexdigest(),
            'reply_chars': len(resolver.reply), 'calls': len(provider.requests), 'counts': resolver.budget.counts})
    cut = '¿Qué dato adicional necesitas para completar la receta '+('a'*240)
    provider = Decisions([{'goal': 'conversation', 'tool': 'clarify', 'arguments': {'question': cut[:240]}}])
    resolver = Resolver(provider, Mock(), Mock(), lambda: None, Mock(),
                        {'steps': 3, 'queries': 3, 'inferences': 3}, 'synthetic-cut', time.monotonic()+5)
    states = list(resolver.run('Ayúdame con una receta.'))
    report['incomplete'] = {'chars': len(resolver.reply), 'state': states[-1]['state'],
                            'question_ends_with_mark': resolver.reply.endswith('?'),
                            'reason': states[-1]['resolution']['reason']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
