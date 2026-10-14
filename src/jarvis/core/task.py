"""Private, expiring task state; never a permission or a tool result."""
import time


TTL = 1800
MAX_TURNS = 4


def current(value, turn, now=None):
    now = time.time() if now is None else now
    if not isinstance(value, dict) or value.get('version') != 1:
        return None
    if now > value.get('expires', 0) or not 0 <= turn - value.get('turn', -100) <= MAX_TURNS:
        return None
    return value


def task(need, goal, arguments, turn=0, pending=None, now=None):
    now = time.time() if now is None else now
    return {'version': 1, 'need': need[:4096], 'hypothesis': goal,
            'entities': {'location': arguments.get('location')} if 'location' in arguments else {},
            'constraints': {k: arguments[k] for k in ('day_offset', 'date', 'weekday') if k in arguments},
            'resolved_arguments': dict(arguments), 'pending': pending,
            'turn': turn, 'updated': now, 'expires': now + TTL}
