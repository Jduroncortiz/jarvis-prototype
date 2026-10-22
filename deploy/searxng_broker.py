"""Private bounded transport for the pinned SearXNG application, not a UI."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import select
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs

QUERY_BUDGET = 5.4


def search_parameters(language, time_range):
    if language not in ('all','en','es','nl','fr','de','en-US','en-GB','es-ES','nl-BE','fr-BE') or time_range not in ('any','day','month','year'):
        raise ValueError('invalid_search_options')
    return {'language':language, 'time_range':time_range}


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(2)

    def log_message(self, *args):
        pass

    def reply(self, result, status=200):
        raw = json.dumps(result).encode() if isinstance(result, dict) else result
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.reply({'status': 'ok'} if self.path == '/healthz' else {'error': 'not_found'},
                   200 if self.path == '/healthz' else 404)

    def do_POST(self):
        if self.path != '/search':
            self.close_connection = True
            self.reply({'error': 'not_found'}, 404)
            return
        if not self.server.slot.acquire(blocking=False):
            self.close_connection = True
            self.reply({'error': 'busy'}, 429)
            return
        child, result, status = None, None, 200
        try:
            lengths = self.headers.get_all('Content-Length', [])
            if (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or
                    len(lengths[0]) > 8 or int(lengths[0]) > 4096 or self.headers.get('Transfer-Encoding')):
                raise ValueError()
            size = int(lengths[0])
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError()
            values = parse_qs(body.decode('utf-8'), strict_parsing=True, max_num_fields=8)
            if set(values) != {'q', 'format', 'language', 'time_range', 'categories', 'engines', 'safesearch', 'pageno'} or any(
                    len(v) != 1 for v in values.values()):
                raise ValueError()
            query = values['q'][0]
            engines = values['engines'][0]
            params = search_parameters(values['language'][0], values['time_range'][0])
            if any(values[k][0] != v for k,v in {'format':'json','categories':'general','safesearch':'0','pageno':'1'}.items()):
                raise ValueError()
            if engines not in ('duckduckgo,bing', 'bing', 'duckduckgo'):
                raise ValueError()
            if not query.strip() or len(query) > 240 or '!' in query or any(w.startswith((':', '?')) for w in query.split()):
                raise ValueError()
            deadline = time.monotonic() + QUERY_BUDGET
            child = subprocess.Popen([sys.executable, '/app/searxng_job.py'], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            data, first = json.dumps({'query': query, 'engines': engines, **params}).encode(), True
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError()
                ready, _, _ = select.select([self.connection], [], [], 0)
                if ready and not self.connection.recv(1, socket.MSG_PEEK):
                    raise ConnectionAbortedError()
                try:
                    raw, _ = child.communicate(data if first else None, timeout=.025)
                    if child.returncode or len(raw) > 131072:
                        raise ValueError()
                    document = json.loads(raw)
                    if not isinstance(document, dict) or not isinstance(document.get('results'), list):
                        raise ValueError()
                    result = raw
                    break
                except subprocess.TimeoutExpired:
                    first = False
        except (ValueError, OSError, TimeoutError, RecursionError):
            result, status = {'error': 'search_failed'}, 503
        finally:
            if child is not None:
                if child.poll() is None:
                    child.kill()
                child.communicate()  # Reap the process and all its engine threads before releasing.
            self.server.slot.release()
        try:
            self.reply(result, status)
        except OSError:
            pass


def main():
    # Fail startup if the pinned configuration cannot initialize, without a query.
    probe = subprocess.run([sys.executable, '-c', 'import searxng_app'], timeout=15,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if probe.returncode:
        raise RuntimeError('SearXNG configuration initialization failed')
    server = ThreadingHTTPServer(('0.0.0.0', 8080), Handler)
    server.slot = threading.Lock()
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
