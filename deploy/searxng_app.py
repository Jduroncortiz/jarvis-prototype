"""Private WSGI wrapper: fixed paths, secret from file and content-free logging."""
import logging
import os
from pathlib import Path


class MetadataOnly(logging.Filter):
    def filter(self, record):
        record.msg, record.args = 'searxng_event', ()
        record.exc_info, record.exc_text, record.stack_info = None, None, None
        return True


handler = logging.StreamHandler()
handler.addFilter(MetadataOnly())
handler.setFormatter(logging.Formatter('%(levelname)s:%(name)s:searxng_event'))
logging.basicConfig(handlers=[handler], level=logging.WARNING, force=True)
secret = Path('/run/secrets/searxng-secret').read_text(encoding='ascii').strip()
if len(secret) < 32 or not secret.isalnum():
    raise RuntimeError('Invalid SearXNG deployment secret')
os.environ['SEARXNG_SECRET'] = secret
os.environ['SEARXNG_SETTINGS_PATH'] = '/etc/searxng/settings.yml'
os.environ['SEARXNG_DEBUG'] = 'false'

from searx.webapp import app as search_app  # noqa: E402
from searx import search  # noqa: E402
from flask import g  # noqa: E402


class ObservedSearch(search.SearchWithPlugins):
    def _get_requests(self):
        g.jarvis_selected = sorted({ref.name for ref in self.search_query.engineref_list})
        requests, timeout = super()._get_requests()
        g.jarvis_dispatched = sorted({entry[0] for entry in requests})
        return requests, timeout


# One pinned upstream API; per-request metadata contains names only, not queries.
search.SearchWithPlugins = ObservedSearch


@search_app.after_request
def engine_metadata(response):
    if response.is_json and response.status_code == 200:
        document = response.get_json()
        document['jarvis_engines'] = {'selected': getattr(g, 'jarvis_selected', []),
                                     'dispatched': getattr(g, 'jarvis_dispatched', [])}
        response.set_data(search_app.json.dumps(document))
    return response


def app(environ, start_response):
    # Only tools can reach this network. No UI, preferences, autocomplete or proxy.
    if environ.get('PATH_INFO') == '/healthz':
        start_response('200 OK', [('Content-Type', 'text/plain'), ('Content-Length', '2')])
        return [b'ok']
    if environ.get('PATH_INFO') != '/search' or environ.get('REQUEST_METHOD') != 'POST':
        start_response('404 Not Found', [('Content-Type', 'text/plain'), ('Content-Length', '0')])
        return [b'']
    return search_app(environ, start_response)
