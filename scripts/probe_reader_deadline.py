"""Repeat the unchanged 0.8-second chunk deadline assertion against real local TCP."""
import argparse
import json
from pathlib import Path
import platform
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
import test_web_deadline as fixture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iterations', type=int, default=20)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.iterations <= 100:
        parser.error('iterations debe estar entre 1 y 100.')
    samples = []
    original = fixture.web.Fetcher
    class Measured(original):
        def fetch(self, *a, **k):
            started = time.monotonic()
            try:
                return super().fetch(*a, **k)
            finally:
                samples.append(round(time.monotonic()-started, 6))
    result = unittest.TestResult()
    with patch.object(fixture.web, 'Fetcher', Measured):
        for _ in range(args.iterations):
            fixture.WebDeadlineTest('test_slow_chunk_metadata_cannot_hold_read1_past_deadline').run(result)
    report = {'platform': platform.platform(), 'python': platform.python_version(),
              'budget': fixture.BUDGET, 'tolerance': fixture.TOLERANCE,
              'maximum_seconds': fixture.BUDGET + fixture.TOLERANCE,
              'iterations': args.iterations, 'samples_seconds': samples,
              'errors': [error for _, error in result.errors], 'failures': [error for _, error in result.failures]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
    return not result.wasSuccessful()


if __name__ == '__main__':
    raise SystemExit(main())
