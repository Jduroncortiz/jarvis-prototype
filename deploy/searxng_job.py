"""One fixed SearXNG JSON query per process; stdout is JSON only."""
import json
import sys
import re
from searxng_broker import search_parameters


def main():
    try:
        document = json.loads(sys.stdin.buffer.read(4097))
        query, engines = document['query'], document.get('engines', 'duckduckgo,bing')
        params = search_parameters(document['language'], document['time_range'])
        if engines not in ('duckduckgo,bing', 'bing', 'duckduckgo'):
            raise ValueError()
        if not isinstance(query, str) or not query.strip() or len(query) > 240 or '!' in query:
            raise ValueError()
        from searxng_app import search_app
        with search_app.test_client() as client:
            response = client.post('/search', data={'q': query, 'format': 'json', 'language': params['language'],
                                                   'time_range': '' if params['time_range'] == 'any' else params['time_range'],
                                                   'engines': engines,
                                                   'safesearch': '0', 'pageno': '1'})
            if response.status_code != 200 or not response.is_json:
                raise ValueError()
            raw = response.get_data()
            if len(raw) > 131072:
                raise ValueError()
            result = json.loads(raw)
            result.setdefault('jarvis_engines', {})['requested'] = engines.split(',')
            # Header emitted by this pinned upstream; never log it or queries.
            result['jarvis_engine_seconds'] = {name:float(ms)/1000 for name,ms in re.findall(
                r'total_\d+_(duckduckgo|bing);dur=([0-9.]+)', response.headers.get('Server-Timing',''))}
            encoded = json.dumps(result).encode()
            if len(encoded) > 131072:
                raise ValueError()
            sys.stdout.buffer.write(encoded)
    except Exception:
        # A job failure is not evidence that either external engine ran/failed.
        sys.stdout.write('{"results":[],"unresponsive_engines":[],"jarvis_error":"search_job_failed"}')


if __name__ == '__main__':
    main()
