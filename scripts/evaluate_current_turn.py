"""Explicit synthetic corpus against one already-loaded local GGUF, never production state."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone, date
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from jarvis.auth import AuthStore
from jarvis.core.sessions import Sessions
from jarvis.models.local import LocalProvider
from jarvis.models.errors import ModelError
from jarvis.state import StateStore
from jarvis.tools.weather import FIELDS, normalized


ROOT = Path(__file__).resolve().parents[1]


class RecordedRuntime(LocalProvider):
    """Raw llama-server only in this opt-in operator probe; alias checked on every health."""
    def __init__(self, profile):
        super().__init__(host='127.0.0.1', port=8082, profile_id=profile)
        self.requests = []
        self.inference_started = None

    @contextmanager
    def _connection(self, deadline):
        with super()._connection(deadline) as connection:
            original = connection.request
            def timed(method, path, *args, **kwargs):
                if path == '/v1/chat/completions':
                    self.inference_started = time.monotonic()
                return original(method, path, *args, **kwargs)
            connection.request = timed
            yield connection

    def _json(self, method, path, payload, deadline, request_id=''):
        result = super()._json(method, path, payload, deadline, request_id)
        if path == '/health':
            models = super()._json('GET', '/v1/models', None, deadline, request_id)
            if [m.get('id') for m in models.get('data', [])] != [self.profile.alias]:
                raise ValueError('Alias del GGUF distinto del perfil solicitado.')
            result = {**result, 'profile': self.profile.summary()}
        return result

    def remember(self, request):
        record = {'purpose': request.purpose, 'max_tokens': request.max_tokens,
                  'sampling': request.sampling,
                  'messages': self._payload(request)['messages'],
                  'response_format': self._payload(request).get('response_format')}
        self.requests.append(record)
        return record

    def generate(self, request):
        record, start = self.remember(request), time.monotonic()
        try:
            result = super().generate(request)
        except ModelError as error:
            record.update(seconds=round(time.monotonic()-start, 4), error_code=error.code)
            raise
        try:
            proposed = json.loads(result.text)
            record['proposal_shape'] = {'goal': proposed.get('goal'), 'tool': proposed.get('tool'),
                                        'request_kind': proposed.get('request_kind'),
                                        'relation': proposed.get('relation'),
                                        'delivery': proposed.get('delivery'),
                                        'argument_keys': list(proposed.get('arguments', {}))}
        except (ValueError, TypeError, AttributeError):
            record['proposal_shape'] = {'error': 'invalid_shape'}
        record.update(seconds=round(time.monotonic()-start, 4), prompt_tokens=result.prompt_tokens,
                      completion_tokens=result.completion_tokens, truncated=result.finish_reason == 'length')
        return result

    def stream(self, request):
        record, start = self.remember(request), time.monotonic()
        try:
            for delta in super().stream(request):
                if delta.text and 'runtime_ttft_seconds' not in record:
                    record['runtime_ttft_seconds'] = round(time.monotonic()-self.inference_started, 4)
                    record['provider_stream_first_text_seconds'] = round(time.monotonic()-start, 4)
                if delta.finish_reason:
                    record.update(prompt_tokens=delta.prompt_tokens, completion_tokens=delta.completion_tokens,
                                  truncated=delta.finish_reason == 'length')
                yield delta
        finally:
            record['seconds'] = round(time.monotonic()-start, 4)


class ControlledTools:
    """Public-place synthetic forecasts; no external queries or real forecast claims."""
    def __init__(self):
        self.actions = []

    def execute(self, action, deadline, request_id, owner, place_id=None):
        self.actions.append({'action': action, 'selected_identity': place_id})
        if action['tool'] != 'weather':
            return {'state': 'failed', 'read': [], 'errors': ['controlled_search_empty']}
        args = action['arguments']
        name = normalized(args.get('location') or '')
        if not name or (name == 'santiago' and place_id is None):
            return {'state': 'clarification', 'reply': '¿Santiago de Chile o Santiago de Compostela?',
                    'choices': [
                        {'name': 'Santiago', 'country': 'Chile', 'country_code': 'CL', 'place_id': 3871336,
                         'timezone': 'America/Santiago', 'aliases': ['Santiago'], 'qualifiers': ['Chile', 'CL']},
                        {'name': 'Santiago de Compostela', 'country': 'España', 'country_code': 'ES', 'place_id': 3109642,
                         'timezone': 'Europe/Madrid', 'aliases': ['Santiago'], 'qualifiers': ['España', 'ES']}]}
        if 'brusel' in name:
            names, country, code, zone = ['Bruselas', 'Brussels'], 'Bélgica', 'BE', 'Europe/Brussels'
        elif 'santiago' in name:
            names, country, code, zone = ['Santiago'], 'Chile', 'CL', 'America/Santiago'
        else:
            names, country, code, zone = ['Lovaina', 'Leuven'], 'Bélgica', 'BE', 'Europe/Brussels'
        local = datetime.now(timezone.utc).astimezone(ZoneInfo(zone)).date()
        target = date.fromisoformat(args['date']) if 'date' in args else local + timedelta(
            days=(args['weekday']-local.weekday()) % 7 if 'weekday' in args else args['day_offset'])
        return {'state': 'api_data', 'reply': f'{names[0]}, {target}: mínima 7 °C, máxima 14 °C; lluvia 80 %.',
                'data': {'kind': 'forecast', 'location': names[0]+', '+country, 'timezone': zone,
                         'identity': {'name': names[0], 'aliases': names, 'country': country,
                                      'country_code': code, 'qualifiers': [country, code, 'Belgium' if code == 'BE' else country]},
                         'date': target.isoformat(), 'request': args,
                         'values': dict(zip(FIELDS, (7, 14, 80, 20))),
                         'units': {k: unit for k, (unit, _, _) in FIELDS.items()}, 'description': 'lluvia'},
                'weather_location': names[0]+', '+code,
                'sources': [{'url': 'https://api.open-meteo.com/v1/forecast', 'provider': 'CONTROLLED FIXTURE, NOT API',
                             'fetched_at': datetime.now(timezone.utc).isoformat(), 'date': target.isoformat()}], 'errors': []}

    def cancel(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--conversation', choices=['weather-advice', 'creative-continuity'])
    parser.add_argument('--length-mode', choices=['manual', 'auto'], default='manual')
    parser.add_argument('--extra-corpus', type=Path)
    args = parser.parse_args()
    corpus = json.loads((ROOT / 'tests/fixtures/current-turn-corpus.json').read_text(encoding='utf-8'))
    if args.extra_corpus:
        corpus['conversations'].extend(json.loads(args.extra_corpus.read_text(encoding='utf-8'))['conversations'])
    provider, tools = RecordedRuntime(args.profile), ControlledTools()
    if not provider.ready():
        raise RuntimeError('Se requiere el perfil ya cargado en loopback:8082; no se descarga ni activa aquí.')
    report = {'profile': provider.profile.summary(), 'when': datetime.now(timezone.utc).isoformat(),
              'code_sha': subprocess.check_output(['git', '-c', 'safe.directory=*', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'worktree_dirty': bool(subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'diff', '--name-only'], cwd=ROOT, text=True).strip()),
              'selected_conversation': args.conversation or 'all',
              'length_mode': args.length_mode, 'manual_tokens': 192,
              'kind': 'REAL GGUF / CONTROLLED TOOLS / NOT DOCKER OR I7', 'rubric': corpus['rubric'], 'turns': []}
    with tempfile.TemporaryDirectory(prefix='jarvis-current-turn-') as directory:
        store = StateStore(directory)
        auth = AuthStore(store)
        auth.bootstrap('synthetic-evaluator', secrets.token_hex(24), assign_legacy=True)
        owner = auth.users()[0]['id']
        auth.update_preferences(owner, {'web_mode': 'automatic', 'temperature': 0, 'seed': 42,
                                        'top_p': 1, 'top_k': 40, 'min_p': 0,
                                        'length_mode': args.length_mode, 'manual_tokens': 192})
        store.update_resolution({'enabled': True})
        os.environ['JARVIS_SEARCH_BACKEND'] = 'searxng'
        for sequence in corpus['conversations']:
            if args.conversation and sequence['id'] != args.conversation:
                continue
            sessions = Sessions(store, provider, tools, auth)
            cid = sessions.owned(owner).create()['id']
            for number, case in enumerate(sequence['turns'], 1):
                # Exercise SQLite reload between every turn, not an in-memory task shortcut.
                sessions = Sessions(store, provider, tools, auth)
                start, before, requests = time.monotonic(), len(tools.actions), len(provider.requests)
                events = list(sessions.stream(cid, case['message'], web_requested=True, owner=owner))
                saved = sessions.owned(owner).get(cid)
                evidence = saved['web_runs'][-1]['evidence']
                record = {'conversation': sequence['id'], 'turn': number, **case,
                          'response': saved['messages'][-1]['content'], 'status': events[-1].get('finish_reason'),
                          'total_seconds': round(time.monotonic()-start, 4),
                          'resolution': evidence.get('resolution'), 'actions': tools.actions[before:],
                          'model_requests': provider.requests[requests:], 'manual_scores': None}
                record['owned_user_history'] = [{'message_id': m['id'], 'text': m['content']}
                                                for m in saved['messages'] if m['role'] == 'user']
                report['turns'].append(record)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                print(json.dumps({'sequence': sequence['id'], 'turn': number, 'status': record['status'],
                                  'seconds': record['total_seconds'], 'counts': (record['resolution'] or {}).get('counts')}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
