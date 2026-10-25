"""Run inside the pinned image, network=none; real Flask/parser/dispatch.

Only engine I/O is controlled. This is NOT a real Bing/DDG availability test.
"""
import io
import json
import runpy
import sys
from unittest.mock import patch

from searxng_app import search_app
from searx.search import Search
from searx.search.processors import PROCESSORS


def exercise(engines):
    selected, dispatched = [], []
    original = Search._get_requests

    def requests(self):
        selected.extend(ref.name for ref in self.search_query.engineref_list)
        return original(self)

    def engine(name):
        def invoke(query, params, container, *args, **kwargs):
            dispatched.append(name)
            container.add_unresponsive_engine(name, 'SearxEngineCaptchaException')
        return invoke

    document = {'query':'public synthetic song', 'language':'en', 'time_range':'any', 'engines':engines}
    class Input:
        buffer = io.BytesIO(json.dumps(document).encode())
    class Output:
        buffer = io.BytesIO()
        def write(self, text): self.buffer.write(text.encode())
    output = Output()
    with patch.object(Search, '_get_requests', requests), \
         patch.object(PROCESSORS['bing'], 'search', engine('bing')), \
         patch.object(PROCESSORS['duckduckgo'], 'search', engine('duckduckgo')), \
         patch.object(sys, 'stdin', Input()), patch.object(sys, 'stdout', output):
        runpy.run_path('/app/searxng_job.py', run_name='__main__')
    result = json.loads(output.buffer.getvalue())
    expected = sorted(engines.split(','))
    assert sorted(selected) == expected, (engines, selected, dispatched, result)
    assert sorted(dispatched) == expected, (engines, dispatched, result)
    assert sorted(result['jarvis_engines']['selected']) == expected, result
    assert sorted(result['jarvis_engines']['dispatched']) == expected, result
    assert sorted(e[0] for e in result['unresponsive_engines']) == expected, result
    print(json.dumps({'requested':expected,'selected':selected,'executed':dispatched,
                      'errors':result['unresponsive_engines']}))


for engines in ('bing','duckduckgo','duckduckgo,bing'):
    exercise(engines)
