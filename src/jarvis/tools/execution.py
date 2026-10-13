"""Bounded tool execution. Internal identities never leave the tools service."""
from collections import OrderedDict, deque
import copy
import json
import os
import re
import threading
import time

from jarvis.tools.web import Fetcher, WebError, lookup
from jarvis.tools.weather import Weather
from jarvis.tools.general import general_lookup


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
        self.weather = Weather(self.cache)
        self.lock = threading.Lock()
        self.active = {}
        self.cancelled = OrderedDict()
        self.quotas = OrderedDict()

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
                if not isinstance(args, dict) or set(args) - {'query', 'url'}:
                    raise WebError('invalid_tool_arguments')
                query, url = args.get('query'), args.get('url')
                if not isinstance(query, str) or not query.strip() or len(query) > 240:
                    raise WebError('invalid_query')
                if payload['tool'] == 'read' and not isinstance(url, str):
                    raise WebError('invalid_url')
                if payload['tool'] in ('search', 'wikipedia') and url is not None:
                    raise WebError('invalid_tool_arguments')
                if payload['tool'] != 'wikipedia' and (url is not None or os.getenv('JARVIS_SEARCH_BACKEND') == 'searxng'):
                    result = general_lookup(query, url, started + seconds, cancellation, self.cache, key[0])
                else:
                    result = lookup(query, url, max(1, started + seconds - time.monotonic()), cancel=cancellation,
                                    backend='wikipedia' if payload['tool'] == 'wikipedia' else None)
                result['tool'] = payload['tool']
            else:
                raise WebError('tool_not_available')
            cancellation.check()
            return {**result, 'tool_seconds': round(time.monotonic() - started, 4)}
        finally:
            with self.lock:
                self.active.pop(key, None)
