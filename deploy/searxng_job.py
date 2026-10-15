"""One fixed SearXNG JSON query per process; stdout is JSON only."""
import json
import sys


def main():
    try:
        document = json.loads(sys.stdin.buffer.read(4097))
        query, engines = document['query'], document.get('engines', 'duckduckgo,bing')
        if engines not in ('duckduckgo,bing', 'bing', 'duckduckgo'):
            raise ValueError()
        if not isinstance(query, str) or not query.strip() or len(query) > 240 or '!' in query:
            raise ValueError()
        from searxng_app import search_app
        with search_app.test_client() as client:
            response = client.post('/search', data={'q': query, 'format': 'json', 'language': 'es',
                                                   'categories': 'general', 'engines': engines,
                                                   'safesearch': '0', 'pageno': '1'})
            if response.status_code != 200 or not response.is_json:
                raise ValueError()
            raw = response.get_data()
            if len(raw) > 131072:
                raise ValueError()
            sys.stdout.buffer.write(raw)
    except Exception:
        sys.stdout.write('{"results":[],"unresponsive_engines":[["duckduckgo","engine_error"],["bing","engine_error"]]}')


if __name__ == '__main__':
    main()
