"""Offline mechanism baseline. No external queries, real GGUF or production state."""
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from jarvis.tools import general
from jarvis.tools.web import WebError


def main():
    found = [{'url': f'https://source{i}.example/report', 'title': 'Cancellation documentation',
              'snippet': 'Cancellation limits', 'status': 'found'} for i in range(5)]
    calls = []
    def fetch(url):
        calls.append(url)
        if url in (found[0]['url'], found[1]['url']):
            raise WebError('http_503')
        return {'url': url, 'media': 'text/plain',
                'text': ('Unrelated introduction. '*500)+'Cancellation does not stop running work.'}
    started = time.monotonic()
    with patch.object(general.SearXNG, 'search', return_value={'found':found, 'errors':[], 'partial':False}), \
            patch.object(general.Fetcher, 'fetch', side_effect=fetch):
        result = general.general_lookup('Cancellation running work', None, started+5)
    print(json.dumps({'kind':'CONTROLLED FIXTURES, NOT SEARCH/GGUF/I7',
        'sha':subprocess.check_output(['git','-c','safe.directory=*','rev-parse','HEAD'], text=True).strip(),
        'scenario':'two failed candidates, useful passage after 6000 characters',
        'attempted_reads':len(calls), 'read_count':len(result['read']),
        'useful_passage':any('does not stop' in p['text'] for p in result['read']),
        'errors':result['errors'], 'wall_seconds':round(time.monotonic()-started,6)}, indent=2))


if __name__ == '__main__':
    main()
