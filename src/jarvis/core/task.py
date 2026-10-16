"""Private, expiring task state; never a permission or a tool result."""
import time
import copy
from uuid import uuid4, uuid5, UUID
import json
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from jarvis.tools.contracts import ToolPlan
from jarvis.tools.places import comparison


TTL = 1800
MAX_TURNS = 4


def continue_identity(candidate, previous):
    """Rebind options to the stable server-owned task, retaining its expiry."""
    if not previous:
        return candidate
    candidate['id'] = previous['id']
    candidate['expires'] = previous['expires']
    if candidate.get('pending'):
        bound = task(candidate['need'], candidate['hypothesis'], candidate['resolved_arguments'],
                     candidate['turn'], candidate['pending'], now=candidate['updated'], identifier=previous['id'])
        candidate['pending'] = bound['pending']
    if 'progress' in previous:
        candidate['progress'] = copy.deepcopy(previous['progress'])
    return candidate


def current(value, turn, now=None):
    now = time.time() if now is None else now
    if not isinstance(value, dict) or value.get('version') != 1:
        return None
    if now > value.get('expires', 0) or not 0 <= turn - value.get('turn', -100) <= MAX_TURNS:
        return None
    return value


def task(need, goal, arguments, turn=0, pending=None, now=None, identifier=None):
    now = time.time() if now is None else now
    identifier = identifier or str(uuid4())
    if pending:
        choices = []
        for c in pending.get('choices', [])[:5]:
            action = c.get('action')
            if not action and goal == 'weather' and type(c.get('place_id')) is int:
                args = {**arguments, 'location': c['name']+', '+c['country_code']}
                if c.get('timezone') and 'date' not in args:
                    local = datetime.fromtimestamp(now, timezone.utc).astimezone(ZoneInfo(c['timezone'])).date()
                    offset = (args['weekday']-local.weekday()) % 7 if 'weekday' in args else args['day_offset']
                    args['date'] = (local+timedelta(days=offset)).isoformat()
                    args.pop('weekday', None)
                action = {'tool': 'weather', 'arguments': args}
            if action:
                try:
                    action = ToolPlan(action['tool'], action['arguments']).document()
                except (KeyError, TypeError, ValueError):
                    continue
                key = json.dumps([action, c.get('place_id')], sort_keys=True, ensure_ascii=True)
                c = {**c, 'action': action, 'task_id': identifier, 'option_id': str(uuid5(UUID(identifier), key))}
            choices.append(c)
        pending = {**pending, 'choices': choices}
    return {'version': 1, 'id': identifier, 'need': need[:4096], 'hypothesis': goal,
            'entities': {'location': arguments.get('location')} if 'location' in arguments else {},
            'constraints': {k: arguments[k] for k in ('day_offset', 'date', 'weekday') if k in arguments},
            'resolved_arguments': dict(arguments), 'pending': pending,
            'turn': turn, 'updated': now, 'expires': now + TTL}


def select(value, message, selection=None):
    """Only the owned, current task supplies a geographic identity, never the client."""
    pending = (value or {}).get('pending') or {}
    choices = [c for c in pending.get('choices', []) if c.get('option_id') and c.get('action')]
    if selection is not None:
        if (not isinstance(selection, dict) or set(selection) != {'task_id', 'option_id'}
                or not all(isinstance(v, str) for v in selection.values())
                or not value or selection['task_id'] != value.get('id')):
            raise ValueError('Aclaración obsoleta o identidad no válida; vuelve a cargar la conversación.')
        matched = [c for c in choices if c['option_id'] == selection['option_id']]
        if len(matched) != 1:
            raise ValueError('Opción de aclaración no válida para esta conversación.')
        return matched[0]
    # Older private tasks have provider labels but no IDs. Text selection can
    # resolve them through fresh geocoding; never invent a geographic identity.
    if value and value.get('hypothesis') == 'weather':
        for c in pending.get('choices', []):
            if not c.get('action') and all(isinstance(c.get(k), str) for k in ('name', 'country')):
                choices.append({**c, 'action': {'tool': 'weather', 'arguments': {
                    **value['resolved_arguments'], 'location': c['name']+', '+c['country']}}})
    if not choices or not isinstance(message, str):
        return None
    parts = [comparison(p) for p in message.split(',')]
    matched = []
    for c in choices:
        names = {comparison(s) for s in [c.get('name') or c.get('label', ''), *c.get('aliases', [])]}
        qualifiers = {comparison(s) for s in (*c.get('qualifiers', []), c.get('country', ''), c.get('country_code', ''), c.get('region', '')) if s}
        if (parts[0] in names and all(p in qualifiers for p in parts[1:])) or (len(parts) == 1 and parts[0] in qualifiers):
            matched.append(c)
    if len(matched) == 1:
        return matched[0]
    if matched:
        return {'ambiguous': True}
    return None
