"""Synthetic local HTTP rejection investigation, not an authentication workaround."""
import argparse
from http.client import HTTPConnection, HTTPResponse
import json
from pathlib import Path
import platform
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tests')]
from auth_helpers import bootstrap, headers
from jarvis.config import Settings
from jarvis.interfaces.account_http import AccountRequestHandler
from jarvis.interfaces.http import make_server


class ObservedHandler(AccountRequestHandler):
    def _read_json(self):
        self.server.probe[self.headers['X-Probe-Id']]['body_reads'] += 1
        return super()._read_json()

    def _send_bytes(self, body, status, content_type):
        key = self.headers.get('X-Probe-Id')
        if key in self.server.probe:
            self.server.probe[key]['server_status'] = int(status)
        return super()._send_bytes(body, status, content_type)


class DelayedBody(HTTPConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.writes = 0

    def send(self, data):
        self.writes += 1
        if self.writes > 1:
            time.sleep(.03)
        return super().send(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--attempts', type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.attempts <= 100:
        parser.error('attempts must be 1..100')
    report = {'kind': 'SYNTHETIC LOCAL HTTP / NO PRODUCTION STATE OR CREDENTIALS',
              'platform': platform.platform(), 'python': platform.python_version(),
              'code_sha': subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'expected_status': 403, 'expected_body_reads': 0, 'runs': []}
    with tempfile.TemporaryDirectory(prefix='jarvis-http-probe-') as directory:
        bootstrap(directory)
        server = make_server(Settings('127.0.0.1', 0, 'fake-test', 'test', 'ERROR', state_dir=directory))
        server.RequestHandlerClass = ObservedHandler
        server.probe = {}
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            actor = headers(server, 'admin')
            for guard in ('origin', 'csrf'):
                for variant in ('http_client', 'delayed_body', 'single_write'):
                    for number in range(args.attempts):
                        key = f'{guard}-{variant}-{number}'
                        row = {'guard': guard, 'variant': variant, 'attempt': number+1, 'body_reads': 0}
                        server.probe[key] = row
                        h = {**actor, 'X-Probe-Id': key}
                        h['Origin' if guard == 'origin' else 'X-CSRF-Token'] = 'http://evil.example' if guard == 'origin' else 'bad'
                        connection = None
                        try:
                            if variant == 'single_write':
                                connection = socket.create_connection(('127.0.0.1', server.server_port), timeout=3)
                                h['Content-Length'] = '2'
                                wire = 'POST /api/voice HTTP/1.1\r\n'+''.join(f'{k}: {v}\r\n' for k,v in h.items())+'\r\n{}'
                                connection.sendall(wire.encode('ascii'))
                                response = HTTPResponse(connection)
                                response.begin()
                            else:
                                kind = DelayedBody if variant == 'delayed_body' else HTTPConnection
                                connection = kind('127.0.0.1', server.server_port, timeout=3)
                                connection.request('POST', '/api/voice', '{}', h)
                                response = connection.getresponse()
                            row['status'] = response.status
                            response.read()
                            response.close()
                        except OSError as error:
                            row.update(error_type=type(error).__name__, errno=error.errno,
                                       winerror=getattr(error, 'winerror', None), traceback=traceback.format_exc())
                        finally:
                            if connection:
                                connection.close()
                        report['runs'].append(row)
        finally:
            server.shutdown()
            worker.join(3)
            server.server_close()
            report['worker_alive'] = worker.is_alive()
    report['all_expected'] = not report['worker_alive'] and all(r.get('status') == 403 and r['body_reads'] == 0 for r in report['runs'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'all_expected': report['all_expected'], 'runs': len(report['runs']),
                      'aborts': sum('error_type' in r for r in report['runs']),
                      'body_reads': sum(r['body_reads'] for r in report['runs'])}))
    return 0 if report['all_expected'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
