"""Explicit loopback GGUF probe. Persist metrics/codes, never raw model output."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
import types
from uuid import uuid4

from jarvis.core.adaptive import Resolver
from jarvis.core.task import task, select
from jarvis.models.base import ModelResponse
from jarvis.models.local import LocalProvider
from jarvis.tools.execution import Cache
from jarvis.tools.weather import Weather
from jarvis.tools.web import Fetcher


BASE = 'e3756b621253d3ecb11824b3d2322018de3e7f23'


def baseline(path):
    source = subprocess.check_output(['git', '-c', 'safe.directory=*', 'show', BASE+':'+path], text=True, encoding='utf-8')
    module = types.ModuleType('probe_baseline')
    exec(compile(source, path, 'exec'), module.__dict__)
    return module


class Loopback(LocalProvider):
    def __init__(self, profile):
        super().__init__(host='127.0.0.1', port=8082, profile_id=profile)

    def _json(self, method, path, payload, deadline, request_id=None):
        # This explicit probe targets the operator's fixed, already loaded runtime.
        import urllib.request
        data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
        request = urllib.request.Request('http://127.0.0.1:8082'+path, data=data, method=method,
                                        headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=max(.1, deadline-time.monotonic())) as response:
            return json.load(response)

    def generate(self, request):
        result = self._json('POST', '/v1/chat/completions', self._payload(request), time.monotonic()+request.timeout)
        choice = result['choices'][0]
        usage = result['usage']
        return ModelResponse(self.name, choice['message'].get('content') or '', usage['prompt_tokens'],
                             usage['completion_tokens'], choice['finish_reason'])


def measure(resolver_type, provider, prior):
    start = time.monotonic()
    resolver = resolver_type(provider, lambda a, end: {'state': 'failed', 'errors': ['probe_no_second_action']},
                             lambda _: None, lambda: None, lambda _: None,
                             {'steps': 1, 'queries': 1, 'inferences': 1}, str(uuid4()), start+120)
    validation = []
    original = resolver.decider.call
    def inspected(kind, document):
        value = original(kind, document)
        if kind == 'context':
            if not isinstance(value, dict) or set(value) != {'relation', 'need', 'goal', 'tool', 'arguments'}:
                validation.append({'phase': kind, 'reason': 'schema_invalid'})
            elif value['relation'] not in ('continue', 'replace', 'ambiguous'):
                validation.append({'phase': kind, 'reason': 'relation_invalid'})
            elif not isinstance(value['need'], str) or not 1 <= len(value['need']) <= 4096:
                validation.append({'phase': kind, 'reason': 'need_invalid'})
        return value
    resolver.decider.call = inspected
    events = list(resolver.run('Lovaina, Bélgica', {'task': prior, 'turn': 1}))
    record = {'state': events[-1]['state'], 'reason': events[-1]['resolution']['reason'],
              'counts': resolver.budget.counts, 'usage': resolver.budget.usage,
              'seconds': round(time.monotonic()-start, 4),
              'failure': [e for e in resolver.trace if e['kind'] == 'failure'] or validation}
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', default='qwen35-4b-hauhaucs-q4km')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    provider = Loopback(args.profile)
    provider._json('GET', '/health', None, time.monotonic()+5)
    models = provider._json('GET', '/v1/models', None, time.monotonic()+5)
    if [m.get('id') for m in models.get('data', [])] != [provider.profile.alias]:
        raise RuntimeError('Runtime alias does not match selected profile')
    old = baseline('src/jarvis/core/adaptive.py')
    old_weather = baseline('src/jarvis/tools/weather.py').Weather(Cache())
    # Real, bounded geocoding reproduces the old options; forecast is a separate probe.
    geo, choices = old_weather.geocode('Leuven, Bélgica', Fetcher(time.monotonic()+20), 'probe')
    prior = task('Qué tiempó hará mañana en Leuven, Bélgica?', 'weather',
                 {'location': 'Leuven, Bélgica', 'day_offset': 1},
                 pending={'question': 'Indica ciudad y país.', 'choices': choices})
    before = measure(old.Resolver, provider, prior)
    after = measure(Resolver, provider, prior)
    enriched = Weather(Cache()).geocode('Leuven, Bélgica', Fetcher(time.monotonic()+20), 'probe')[0]
    if not enriched:
        raise RuntimeError('No unique geographic identity')
    pending = task(prior['need'], 'weather', prior['resolved_arguments'], pending={
        'question': '¿Qué ubicación?', 'choices': [{**choices[0], 'name': enriched['name'],
            'country': enriched['country'], 'country_code': enriched['country_code'],
            'place_id': enriched['id'], 'aliases': enriched['aliases']}]})
    choice = select(pending, 'Lovaina, Bélgica')
    start = time.monotonic()
    action = choice['action']
    result = Weather(Cache()).execute({**action['arguments'], 'place_id': choice['place_id']},
                                     Fetcher(time.monotonic()+20), 'probe')
    direct = {'counts': {'steps': 1, 'queries': 1, 'inferences': 0}, 'seconds': round(time.monotonic()-start, 4),
              'state': result['state'], 'date': result['data']['date'], 'location': result['data']['location'],
              'place_id': choice['place_id']}
    record = {'base': BASE, 'profile': provider.profile.summary(), 'when': datetime.now(timezone.utc).isoformat(),
              'machine': 'operator_must_record_hardware', 'old_geocoding': {'resolved': bool(geo), 'choices': choices},
              'before': before, 'compact_context': after, 'direct_structured_choice': direct,
              'limitations': 'single samples; synthetic pending task; real GGUF and Open-Meteo, not Docker/i7'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(record, ensure_ascii=False))


if __name__ == '__main__':
    main()
