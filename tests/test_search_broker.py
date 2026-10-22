import ast
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import importlib.util
import logging
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

spec = importlib.util.spec_from_file_location('search_broker', Path('deploy/searxng_broker.py'))
broker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(broker)


class SearchBrokerTest(unittest.TestCase):
    def test_disconnect_deadline_reap_and_next_query(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), broker.Handler)
        server.slot = threading.Lock()
        worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02})
        worker.start()
        children = []
        original = subprocess.Popen
        def child(command, **kwargs):
            self.assertEqual(command[1], '/app/searxng_job.py')
            delay = 10 if len(children) < 2 else 0
            process = original([sys.executable, '-c', f'import time; time.sleep({delay}); print(\'{{"results":[]}}\')'], **kwargs)
            children.append(process)
            return process
        body = urlencode({'q': 'NASA Artemis', 'format': 'json', 'language': 'en', 'time_range':'day', 'categories': 'general',
                          'engines': 'duckduckgo,bing', 'safesearch': 0, 'pageno': 1})
        try:
            with patch.object(broker.subprocess, 'Popen', side_effect=child), patch.object(broker, 'QUERY_BUDGET', .3):
                first = HTTPConnection('127.0.0.1', server.server_port, timeout=1)
                first.request('POST', '/search', body)
                limit = time.monotonic()+1
                while not children and time.monotonic() < limit:
                    time.sleep(.01)
                started = time.monotonic()
                first.close()
                while server.slot.locked() and time.monotonic() < started+.5:
                    time.sleep(.01)
                self.assertFalse(server.slot.locked())
                self.assertIsNotNone(children[0].poll())
                second = HTTPConnection('127.0.0.1', server.server_port, timeout=1)
                started = time.monotonic()
                second.request('POST', '/search', body)
                response = second.getresponse()
                response.read()
                self.assertEqual(response.status, 503)
                second.close()
                self.assertLess(time.monotonic()-started, .3+.35)
                self.assertIsNotNone(children[1].poll())
                third = HTTPConnection('127.0.0.1', server.server_port, timeout=1)
                third.request('POST', '/search', body)
                response = third.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
                third.close()
                self.assertFalse(server.slot.locked())
        finally:
            server.shutdown()
            server.server_close()
            worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertTrue(all(p.poll() is not None for p in children))

    def test_logging_filter_removes_query_secrets_and_traceback(self):
        tree = ast.parse(Path('deploy/searxng_app.py').read_text())
        definition = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'MetadataOnly')
        namespace = {'logging': logging}
        exec(compile(ast.Module(body=[definition], type_ignores=[]), '<metadata-filter>', 'exec'), namespace)
        record = logging.LogRecord('searx.engines.bing', logging.ERROR, 'engine', 1,
                                   'password query=%s cookie=secret', ('history',), (ValueError, ValueError('private'), None))
        record.stack_info = 'private history'
        namespace['MetadataOnly']().filter(record)
        self.assertEqual(record.getMessage(), 'searxng_event')
        self.assertIsNone(record.exc_info)
        self.assertIsNone(record.stack_info)
