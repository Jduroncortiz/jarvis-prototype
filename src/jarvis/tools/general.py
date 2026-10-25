"""Private fixed SearXNG API and a separate SSRF-protected public page reader."""
from datetime import datetime, timezone
import hashlib
from http.client import HTTPConnection, HTTPException
import ipaddress
import json
import socket
import subprocess
import sys
import time
import math
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from jarvis.tools.web import Fetcher, NetworkDeadline, RESOLVE_CODE, WebError, valid_url, public_address, RequestBudget
from jarvis.tools.search_options import options
from jarvis.tools.passages import select_passages, rank_candidates


INTERNAL_SERVICES = frozenset(('searxng', 'jarvis-tools', 'llama-runtime', 'model-manager'))


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def fixed_addresses(deadline, cancel, host='searxng'):
    if host not in INTERNAL_SERVICES:
        raise WebError('invalid_internal_service')
    # Fixed service name ONLY. This is not the public URL resolver/reader.
    child = subprocess.Popen([sys.executable, '-c', RESOLVE_CODE, host],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        limit = min(deadline, time.monotonic() + 1)
        while True:
            if cancel:
                cancel.check()
            budget = min(.05, limit - time.monotonic())
            if budget <= 0:
                raise WebError('search_dns_timeout')
            try:
                raw, _ = child.communicate(timeout=budget)
                if child.returncode or len(raw) > 4096:
                    raise ValueError()
                addresses = json.loads(raw)
                if not isinstance(addresses, list) or not addresses:
                    raise ValueError()
                if not all(isinstance(a, str) and ipaddress.ip_address(a).is_private and
                           not ipaddress.ip_address(a).is_unspecified and not ipaddress.ip_address(a).is_multicast for a in addresses):
                    raise ValueError()
                return addresses
            except subprocess.TimeoutExpired:
                continue
    except (ValueError, OSError) as error:
        if isinstance(error, WebError):
            raise
        raise WebError('search_internal_unavailable') from None
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate()


class InternalConnection(HTTPConnection):
    def __init__(self, address, guard, host='searxng', port=8080):
        if host not in INTERNAL_SERVICES and host != '127.0.0.1':
            raise WebError('invalid_internal_service')
        super().__init__(host, port)
        self.address, self.guard = address, guard

    def connect(self):
        family = socket.AF_INET6 if ipaddress.ip_address(self.address).version == 6 else socket.AF_INET
        self.sock = socket.socket(family, socket.SOCK_STREAM)
        self.guard.track(self.sock)
        self.guard.remaining()
        # Internal services legitimately compute before sending headers. Their
        # inactivity wait must not replace the absolute socket-owning deadline.
        self.sock.settimeout(self.guard.deadline - time.monotonic())
        self.sock.connect((self.address, self.port))
        self.guard.remaining()
        if ipaddress.ip_address(self.sock.getpeername()[0]) != ipaddress.ip_address(self.address):
            raise WebError('search_internal_peer_mismatch')
        self.guard.track(self.sock.dup())


class SearXNG:
    def search(self, query, deadline, cancel=None, engine='both', search_language=None, time_range='any'):
        try:
            params = options(query, search_language, time_range)
        except (ValueError, TypeError):
            raise WebError('invalid_search_options') from None
        if engine not in ('both', 'bing', 'duckduckgo'):
            raise WebError('invalid_engine')
        if not isinstance(query, str) or not query.strip() or len(query) > 240 or '!' in query or any(
                word.startswith((':', '?')) for word in query.split()):
            raise WebError('invalid_query')
        guard = NetworkDeadline(min(deadline, time.monotonic() + 6))
        connection, response = None, None
        try:
            if cancel:
                cancel.add(guard)
            guard.start()
            address = fixed_addresses(guard.deadline, cancel)[0]
            guard.remaining()
            connection = InternalConnection(address, guard)
            body = urlencode({'q': query, 'format': 'json', 'language': params['search_language'], 'time_range': params['time_range'], 'categories': 'general',
                              'engines': 'duckduckgo,bing' if engine == 'both' else engine, 'safesearch': 0, 'pageno': 1}).encode()
            connection.request('POST', '/search', body, {'Content-Type': 'application/x-www-form-urlencoded',
                                                       'Accept': 'application/json', 'Accept-Encoding': 'identity'})
            response = connection.getresponse()
            guard.remaining()
            if response.status != 200 or response.headers.get_content_type() != 'application/json':
                raise WebError('search_internal_http_error')  # Never follow an internal redirect.
            if response.getheader('Content-Encoding', 'identity') != 'identity':
                raise WebError('search_invalid_encoding')
            lengths = response.headers.get_all('Content-Length', [])
            if len(lengths) > 1 or (lengths and (not lengths[0].isascii() or not lengths[0].isdigit() or
                                               len(lengths[0]) > 8 or int(lengths[0]) > 131072)):
                raise WebError('search_response_too_large')
            raw = bytearray()
            while True:
                guard.remaining()
                chunk = response.read1(8192)
                guard.remaining()
                if not chunk:
                    break
                raw.extend(chunk)
                if len(raw) > 131072:
                    raise WebError('search_response_too_large')
            if lengths and len(raw) != int(lengths[0]):
                raise WebError('search_incomplete_response')
            document = json.loads(raw)
            if not isinstance(document, dict) or not isinstance(document.get('results'), list):
                raise WebError('search_invalid_response')
            errors = []
            requested = ['duckduckgo','bing'] if engine == 'both' else [engine]
            metadata = document.get('jarvis_engines', {})
            def names(key):
                value = metadata.get(key, []) if isinstance(metadata, dict) else []
                return sorted({n for n in value if n in ('duckduckgo','bing')}) if isinstance(value, list) else []
            selected, dispatched = names('selected'), names('dispatched')
            selection_mismatch = bool(selected and set(selected) != set(requested))
            if selection_mismatch:
                errors.append('search_engine_selection_mismatch')
            if document.get('jarvis_error') == 'search_job_failed':
                errors.append('search_job_failed')
            for entry in document.get('unresponsive_engines', [])[:8]:
                if isinstance(entry, (tuple, list)) and len(entry) >= 2 and entry[0] in ('duckduckgo', 'bing'):
                    reason = str(entry[1]).lower()
                    category = 'captcha' if 'captcha' in reason else 'timeout' if 'timeout' in reason else 'blocked' if any(
                        word in reason for word in ('denied', '429', '403', 'too many')) else 'engine_error'
                    errors.append(entry[0] + ':' + category)
            found, seen = [], set()
            for entry in ([] if selection_mismatch else document['results'][:10]):
                if not isinstance(entry, dict) or not isinstance(entry.get('title'), str):
                    continue
                try:
                    url = canonical(entry.get('url'))
                except WebError:
                    errors.append('blocked_or_invalid_result')
                    continue
                if url in seen:
                    continue
                seen.add(url)
                found.append({'url': url, 'title': entry['title'][:200], 'status': 'found',
                              'snippet': str(entry.get('content', ''))[:400], 'fetched_at': timestamp(),
                              'date': None, 'engine': 'SearXNG',
                              'engines': [e for e in entry.get('engines', []) if e in ('duckduckgo','bing')][:2]})
                if len(found) == 5:
                    break
            timing = document.get('jarvis_engine_seconds', {})
            timing = {k:round(v,4) for k,v in timing.items() if k in ('bing','duckduckgo') and type(v) in (int,float)
                      and math.isfinite(v) and 0 <= v <= 10} if isinstance(timing, dict) else {}
            return {'found': found, 'errors': errors, 'partial': bool(errors), 'engine': 'SearXNG', 'engine_seconds':timing,
                    'engines_requested':requested, 'engines_selected':selected, 'engines_attempted':dispatched,
                    'engine_observation':'upstream_dispatch' if isinstance(metadata,dict) and 'dispatched' in metadata else 'unavailable'}
        except (OSError, HTTPException, ValueError, TypeError, RecursionError) as error:
            guard.remaining()
            if isinstance(error, WebError):
                raise
            raise WebError('search_internal_unavailable') from None
        finally:
            guard.close()
            if cancel:
                cancel.remove(guard)
            if response:
                response.close()
            if connection:
                connection.close()


def canonical(url):
    parts, host = valid_url(url)
    if host == 'localhost' or host.endswith(('.localhost', '.local', '.home', '.internal')):
        raise WebError('blocked_destination')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not public_address(host):
            raise WebError('blocked_destination')
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith('utm_') and k.lower() not in ('fbclid', 'gclid')]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or '/', urlencode(query), ''))


def extract_main(text, deadline, cancel=None, query=''):
    child = subprocess.Popen([sys.executable, '-m', 'jarvis.tools.extract'], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        limit = min(deadline, time.monotonic() + 2)
        data = text.encode('utf-8')
        if len(data) > 512 * 1024:
            raise WebError('extraction_too_large')
        data = json.dumps({'text':text, 'query':query}).encode('utf-8')
        first = True
        while True:
            if cancel:
                cancel.check()
            budget = min(.05, limit - time.monotonic())
            if budget <= 0:
                raise WebError('extraction_timeout')
            try:
                raw, _ = child.communicate(data if first else None, timeout=budget)
                if child.returncode or len(raw) > 65536:
                    raise ValueError()
                result = json.loads(raw)
                if not isinstance(result, dict) or not isinstance(result.get('text'), str) or not result['text'].strip():
                    raise ValueError()
                return result
            except subprocess.TimeoutExpired:
                first = False
    except (ValueError, OSError) as error:
        if isinstance(error, WebError):
            raise
        raise WebError('extraction_failed') from None
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate()


def general_lookup(query, url, deadline, cancel=None, cache=None, partition=None, engine='both',
                   search_language=None, time_range='any', health=None):
    started = time.monotonic()
    try:
        params = options(query, search_language, time_range)
    except (ValueError, TypeError):
        raise WebError('invalid_search_options') from None
    skipped = []
    if url is None:
        names = health.available(engine) if health else (('duckduckgo','bing') if engine == 'both' else (engine,))
        requested = ('duckduckgo','bing') if engine == 'both' else (engine,)
        skipped = [n+':cooldown' for n in requested if n not in names]
        effective = 'both' if len(names) == 2 else names[0] if names else None
        key = ('search', query, effective, params['search_language'], params['time_range'], 0, 'general')
        search = cache.get(partition, key) if cache else None
        if search is None:
            search = SearXNG().search(query, deadline, cancel, effective, **params) if effective else {
                'found':[], 'errors':[], 'partial':True, 'engine':'SearXNG'}
            if health and effective:
                health.observe(names, search['errors'])
            if cache and search['found'] and not search['errors']:
                cache.put(partition, key, search, 120)
        else:
            search = {**search, 'cached': True, 'found': [{**s, 'cached': True} for s in search['found']]}
    else:
        search = {'found': [{'url': canonical(url), 'title': 'URL solicitada', 'status': 'found',
                             'fetched_at': timestamp(), 'date': None}], 'errors': [], 'partial': False}
    search_seconds = time.monotonic() - started
    found, failures = search['found'], list(search['errors'])+skipped
    candidates = rank_candidates(found[:5], query)
    read, digests, workers, attempted = [], set(), [], []
    http_budget = RequestBudget(6)

    def read_page(entry):
        if cancel:
            cancel.check()
        key = ('read', entry['url'], query)
        page = cache.get(partition, key) if cache else None
        timing = {'download_seconds':0, 'extract_seconds':0, 'cached':page is not None}
        begin, stage = time.monotonic(), 'download_seconds'
        try:
            if page is None:
                # Each worker owns its sockets/extractor, but redirects share one HTTP quota.
                fetcher = Fetcher(min(deadline, time.monotonic()+4), cancel=cancel, budget=http_budget)
                begin = time.monotonic()
                response = fetcher.fetch(entry['url'])  # SSRF/DNS/TLS checked on EVERY hop.
                timing['download_seconds'] = round(time.monotonic()-begin, 4)
                begin = time.monotonic()
                stage = 'extract_seconds'
                main = extract_main(response['text'], deadline, cancel, query) if response['media'] != 'text/plain' else {
                    **select_passages(response['text'], query), 'title':entry['title'], 'date':None,
                    'published_at':None, 'updated_at':None, 'method':'plain-text'}
                timing['extract_seconds'] = round(time.monotonic()-begin, 4)
                page = {**main, 'url': canonical(response['url']), 'title': main['title'] or entry['title'],
                        'status': 'read', 'fetched_at': timestamp()}
                if url:
                    page['requested_url'] = url
                if cache:
                    cache.put(partition, key, page, 300)
            else:
                page = {**page, 'cached': True}
            return page, timing, None
        except WebError as error:
            timing[stage] = round(time.monotonic()-begin,4)
            if cancel:
                cancel.check()
            timing['error'] = str(error)
            return None, timing, str(error)

    read_started = time.monotonic()
    # Never enqueue more than two workers. Context manager joins all resources
    # before this operation returns, including deadline/cancellation paths.
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix='jarvis-reader') as pool:
        while candidates:
            if cancel:
                cancel.check()
            if time.monotonic() >= deadline:
                failures.append('network_deadline_exceeded')
                break
            batch = [candidates.pop(0) for _ in range(min(2-len(read), len(candidates)))]
            attempted.extend(e['url'] for e in batch)
            futures = [pool.submit(read_page, e) for e in batch]
            for future in futures:
                page, timing, error = future.result()
                workers.append(timing)
                if error:
                    failures.append(error)
                    continue
                digest = hashlib.sha256(page['text'].encode()).hexdigest()
                if digest in digests or any(p['url'] == page['url'] for p in read):
                    failures.append('duplicate_page_content')
                    continue
                digests.add(digest)
                read.append(page)
            if len(read) >= 2:
                break
    if cancel:
        cancel.check()
    if not read and url:
        found = []  # Never expose a blocked requested URL as obtained evidence.
    return {'found': found, 'read': read, 'errors': failures, 'partial': bool(failures),
            'engine': search.get('engine', 'Public URL reader'), 'search_seconds': round(search_seconds, 4),
            'search_cached': search.get('cached', False),
            'search_options':params, 'engines_skipped':skipped,
            'read_attempted_urls':attempted,
            'engines_requested':list(requested) if url is None else [],
            'engines_selected':search.get('engines_selected', []),
            'engines_attempted':search.get('engines_attempted', []) if not search.get('cached') else [],
            'engine_observation':search.get('engine_observation', 'unavailable'),
            'timing':{'search_wall_seconds':round(search_seconds,4), 'engine_seconds':search.get('engine_seconds', {}),
                      'read_wall_seconds':round(time.monotonic()-read_started,4), 'workers':workers,
                      'http_requests':6-http_budget.remaining, 'max_parallel_reads':2,
                      'search_cached':search.get('cached',False)},
            'read_seconds': round(time.monotonic() - started - search_seconds, 4),
            'error': None if read else 'Sin páginas públicas leídas; los snippets no son evidencia.'}
