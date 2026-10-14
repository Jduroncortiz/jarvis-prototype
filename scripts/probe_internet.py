"""Interactive synthetic Internet probe; reports metrics, never credentials/text."""
import argparse
import getpass
from http.client import HTTPConnection, HTTPSConnection
from http.cookies import SimpleCookie
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

from jarvis.tools.web import NetworkDeadline


class Probe:
    def __init__(self, base):
        self.base = base
        self.target = urlsplit(base)
        if (self.target.scheme not in ('http', 'https') or self.target.hostname not in ('jarvis.home', '127.0.0.1')
                or self.target.path or self.target.query or self.target.fragment or self.target.username):
            raise ValueError('Origen de Jarvis no permitido.')
        self.headers = {'Origin': base, 'Content-Type': 'application/json'}

    def request(self, path, payload, streaming=False):
        started = time.monotonic()
        guard = NetworkDeadline(started+150).start()
        kind = HTTPSConnection if self.target.scheme == 'https' else HTTPConnection
        connection = kind(self.target.hostname, self.target.port or (443 if self.target.scheme == 'https' else 80), timeout=2)
        try:
            connection.connect()
            guard.track(connection.sock)
            guard.track(connection.sock.dup())
            connection.sock.settimeout(150)
            connection.request('GET' if payload is None else 'POST', path, None if payload is None else json.dumps(payload), self.headers)
            response = connection.getresponse()
            if not streaming:
                raw = response.read(65537)
                if len(raw) > 65536:
                    raise ValueError('Respuesta excesiva.')
                return response.status, json.loads(raw), response.getheader('Set-Cookie')
            if response.status != 200:
                raise ValueError('Stream no disponible.')
            evidence, final, first = {}, None, None
            headers_seconds = time.monotonic()-started
            while True:
                line = response.readline(65537)
                guard.remaining()
                if not line:
                    break
                if len(line) > 65536:
                    raise ValueError('Evento excesivo.')
                if not line.startswith(b'data: '):
                    continue
                event = json.loads(line[6:])
                if event['type'] == 'navigation':
                    evidence = event
                if event['type'] == 'delta' and event.get('text') and first is None:
                    first = time.monotonic()-started
                if event['type'] == 'done':
                    final = event
            if final is None:
                raise ValueError('Stream incompleto.')
            return {'http_headers_seconds': headers_seconds, 'chat_first_content_seconds': first,
                    'chat_total_seconds': time.monotonic()-started, 'coordinator_seconds': final.get('total_seconds'),
                    'tool_seconds': evidence.get('tool_seconds'), 'search_seconds': evidence.get('search_seconds'),
                    'read_seconds': evidence.get('read_seconds'), 'state': evidence.get('state'),
                    'found_count': len(evidence.get('found', [])), 'read_count': len(evidence.get('read', [])),
                    'api_count': len(evidence.get('sources', [])), 'errors': evidence.get('errors', []),
                    'finish_reason': final['finish_reason'], 'error_code': final.get('code'),
                    'resolution_counts': evidence.get('resolution', {}).get('counts'),
                    'inference_usage': evidence.get('resolution', {}).get('inference_usage'),
                    'resolution_reason': evidence.get('resolution', {}).get('reason'),
                    'usage': final.get('usage'), 'truncated': final.get('truncated', False)}
        finally:
            guard.close()
            connection.close()

    def login(self, user, password):
        status, actor, raw = self.request('/api/login', {'username': user, 'password': password})
        if status != 200:
            raise ValueError('No se pudo iniciar sesion.')
        cookie = SimpleCookie(raw)
        self.headers.update({'Cookie': 'jarvis_session='+cookie['jarvis_session'].value, 'X-CSRF-Token': actor['csrf']})

    def conversation(self):
        status, result, _ = self.request('/api/conversations', {'title': 'Validacion sintetica Internet'})
        if status != 201:
            raise ValueError('No se pudo crear conversacion.')
        cid = result['id']
        self.request('/api/conversations/'+cid+'/options', {'web_mode': 'automatic'})
        return cid

    def run(self, cases, suite='internet'):
        filename = {'internet':'internet-cases.json', 'adaptive':'adaptive-cases.json'}[suite]
        corpus = json.loads((Path(__file__).resolve().parents[1]/'config'/filename).read_text())['cases']
        status, snapshot, _ = self.request('/api/settings', None)
        if status != 200:
            raise ValueError('Configuracion no disponible.')
        selected = {case for case in cases}
        for item in corpus:
            if item['id'] in selected and item.get('requires'):
                selected.add(item['requires'])
        cid = self.conversation()
        for item in corpus:
            if item['id'] not in selected:
                continue
            if item.get('new_conversation'):
                cid = self.conversation()
            metrics = self.request(f'/api/conversations/{cid}/stream', {'message': item['message']}, streaming=True)
            yield {'case': item['id'], 'conversation_id': cid,
                   'model_profile': (snapshot.get('active_profile') or {}).get('id'),
                   'model_readiness': (snapshot.get('readiness') or {}).get('status'), **metrics}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='https://jarvis.home')
    parser.add_argument('--user', required=True)
    parser.add_argument('--cases', default='1,2,9,13')
    parser.add_argument('--suite', choices=('internet', 'adaptive'), default='internet')
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        parser.error('Terminal interactiva requerida para la contrasena.')
    cases = [int(v) for v in args.cases.split(',')]
    if not cases or any(not 1 <= c <= 20 for c in cases):
        parser.error('Casos entre 1 y 20.')
    probe = Probe(args.base)
    try:
        probe.login(args.user, getpass.getpass('Contrasena: '))
        for result in probe.run(cases, args.suite):
            print(json.dumps(result))
    finally:
        if 'Cookie' in probe.headers:
            probe.request('/api/logout', {})


if __name__ == '__main__':
    main()
