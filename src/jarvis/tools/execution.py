"""Bounded tool execution. Internal identities never leave the tools service."""
from collections import OrderedDict, deque
import copy
import json
import os
import re
import threading
import time

from jarvis.tools.web import Fetcher, WebError, lookup, wiki_lookup
from jarvis.tools.weather import Weather
from jarvis.tools.general import general_lookup
from jarvis.tools.search_options import EngineHealth
from jarvis.i18n import using, language


class Cancellation:
    def __init__(self):
        self.event = threading.Event()
        self.lock = threading.Lock()
        self.guards = set()

    def check(self):
        if self.event.is_set():
            raise WebError('tool_cancelled')

    def add(self, guard):
        with self.lock:
            self.check()
            self.guards.add(guard)

    def remove(self, guard):
        with self.lock:
            self.guards.discard(guard)

    def cancel(self):
        with self.lock:
            self.event.set()
            for guard in self.guards:
                guard._expire()


class Cache:
    def __init__(self, clock=time.monotonic):
        self.clock, self.entries = clock, OrderedDict()
        self.lock = threading.Lock()

    def get(self, partition, key):
        with self.lock:
            entry = self.entries.get((partition, key))
            if entry and entry[0] > self.clock():
                self.entries.move_to_end((partition, key))
                return copy.deepcopy(entry[1])
            self.entries.pop((partition, key), None)

    def put(self, partition, key, value, ttl):
        if len(json.dumps(value).encode()) > 32768:
            return
        with self.lock:
            self.entries[(partition, key)] = (self.clock() + ttl, copy.deepcopy(value))
            while len(self.entries) > 128:
                self.entries.popitem(last=False)


class Engine:
    def __init__(self):
        self.cache = Cache()
        self.engine_health = EngineHealth()
        self.weather = Weather(self.cache)
        self.lock = threading.Lock()
        self.active = {}
        self.cancelled = OrderedDict()
        self.quotas = OrderedDict()
        self.weather_quota = deque()

    @staticmethod
    def identity(payload):
        for key in ('partition', 'request_id'):
            if not isinstance(payload.get(key), str) or not re.fullmatch(r'[a-f0-9-]{32,64}', payload[key]):
                raise WebError('invalid_tool_identity')
        return payload['partition'], payload['request_id']

    def cancel(self, payload):
        key = self.identity(payload)
        with self.lock:
            self.cancelled[key] = time.monotonic() + 21
            while len(self.cancelled) > 128:
                self.cancelled.popitem(last=False)
            current = self.active.get(key)
            if current:
                current.cancel()
        return {'cancelled': bool(current)}

    def execute(self, payload):
        locale = payload.get('language', 'es')
        try:
            language(locale)
        except ValueError:
            raise WebError('invalid_tool_language') from None
        with using(locale):
            return self._execute({k:v for k,v in payload.items() if k != 'language'})

    def _execute(self, payload):
        if set(payload) != {'partition', 'request_id', 'tool', 'arguments', 'seconds'}:
            raise WebError('invalid_tool_contract')
        key = self.identity(payload)
        seconds = payload['seconds']
        if type(seconds) not in (int, float) or not 1 <= seconds <= 20:
            raise WebError('invalid_timeout')
        started = time.monotonic()
        cancellation = Cancellation()
        with self.lock:
            if self.cancelled.get(key, 0) > started:
                raise WebError('tool_cancelled')
            quota = self.quotas.setdefault(key[0], deque())
            while quota and quota[0] <= started - 600:
                quota.popleft()
            if len(quota) >= 30:
                raise WebError('tool_quota_exceeded')
            if payload.get('tool') == 'weather':
                while self.weather_quota and self.weather_quota[0] <= started - 86400:
                    self.weather_quota.popleft()
                if len(self.weather_quota) >= 2000 or sum(t > started - 3600 for t in self.weather_quota) >= 300:
                    raise WebError('tool_quota_exceeded')
                self.weather_quota.append(started)
            quota.append(started)
            self.quotas.move_to_end(key[0])
            while len(self.quotas) > 256:
                self.quotas.popitem(last=False)
            if key in self.active:
                raise WebError('duplicate_tool_operation')
            self.active[key] = cancellation
        try:
            cancellation.check()
            fetcher = Fetcher(started + seconds, cancel=cancellation)
            if payload['tool'] == 'weather':
                result = self.weather.execute(payload['arguments'], fetcher, key[0])
            elif payload['tool'] in ('search', 'read', 'wikipedia'):
                args = payload['arguments']
                extras = {'engine','search_language','time_range'} if payload['tool'] == 'search' else set()
                if (not isinstance(args, dict) or set(args) - {'query', 'url'} - extras
                        or args.get('engine', 'both') not in ('both', 'bing', 'duckduckgo')):
                    raise WebError('invalid_tool_arguments')
                query, url = args.get('query'), args.get('url')
                if not isinstance(query, str) or not query.strip() or len(query) > 240:
                    raise WebError('invalid_query')
                if payload['tool'] == 'read' and not isinstance(url, str):
                    raise WebError('invalid_url')
                if payload['tool'] in ('search', 'wikipedia') and url is not None:
                    raise WebError('invalid_tool_arguments')
                if payload['tool'] == 'wikipedia':
                    cache_key = ('wikipedia', query)
                    result = self.cache.get(key[0], cache_key)
                    if result is None:
                        result = wiki_lookup(query, seconds, cancellation, fetcher)
                        if result['read'] and not result.get('errors'):
                            self.cache.put(key[0], cache_key, result, 3600)
                    else:
                        result = {**result, 'read': [{**s, 'cached': True} for s in result['read']]}
                elif url is not None or os.getenv('JARVIS_SEARCH_BACKEND') == 'searxng':
                    result = general_lookup(query, url, started + seconds, cancellation, self.cache, key[0], args.get('engine', 'both'),
                                            args.get('search_language'), args.get('time_range','any'), self.engine_health)
                elif os.getenv('JARVIS_SEARCH_BACKEND') == 'duckduckgo-html':
                    result = lookup(query, url, seconds, cancel=cancellation)
                else:
                    raise WebError('general_search_not_available')
                result['tool'] = payload['tool']
            else:
                raise WebError('tool_not_available')
            cancellation.check()
            return {**result, 'tool_seconds': round(time.monotonic() - started, 4)}
        finally:
            with self.lock:
                self.active.pop(key, None)
