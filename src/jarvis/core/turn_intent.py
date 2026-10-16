"""Current-turn constraints and owned evidence, independent of model hypotheses."""
import time
import re
import unicodedata
from datetime import datetime

from jarvis.tools.places import comparison
from jarvis.tools.weather import explicit_arguments, constraint_edit, forecast_only, normalized


EVIDENCE_TTL = 600


def forecast_requirement(message, previous=None):
    """Literal data obligations, not authority inferred from a model's tool choice."""
    message = unicodedata.normalize('NFC', message).strip().lstrip('¿¡')
    continuing = (previous or {}).get('hypothesis') == 'weather'
    edit = constraint_edit(message) if continuing else None
    if continuing and not edit:
        # A correction frame only modifies a task when its entire complement
        # consists of arguments. A new deliverable is not an argument edit.
        frame = re.match(r'^(?:(?:queria|quise|quiero)\s+decir|me\s+referia\s+a|correccion)\s*:?\s+',
                         normalized(message).strip(' ¿¡'))
        if frame:
            edit = constraint_edit(message[frame.end():])
    if not forecast_only(message) and not edit:
        return None
    arguments, origins = reconcile(message, {}, previous if continuing else None)
    arguments.setdefault('location', None)
    return {'arguments': arguments, 'provenance': origins, 'continuing': continuing,
            'reason': 'argument_edit' if edit else 'literal_forecast'}


def reconcile(message, arguments, previous=None):
    inherited = {k: v for k, v in (previous or {}).get('resolved_arguments', {}).items()
                 if (previous or {}).get('hypothesis') == 'weather' and k in ('location', 'day_offset', 'date', 'weekday')}
    explicit = explicit_arguments(message)
    merged = {**inherited, **arguments, **explicit}
    if inherited and not any(k in explicit for k in ('day_offset', 'date', 'weekday')):
        for key in ('day_offset', 'date', 'weekday'):
            merged.pop(key, None)
            if key in inherited:
                merged[key] = inherited[key]
    if any(k in explicit for k in ('day_offset', 'date', 'weekday')):
        for key in ('date', 'weekday'):
            if key not in explicit:
                merged.pop(key, None)
    merged.setdefault('day_offset', 0)
    origins = {k: 'explicit' if k in explicit else 'inherited' if k in inherited and merged[k] == inherited[k] else 'resolved'
               for k in merged}
    return merged, origins


def matches_location(request, identity):
    if not isinstance(request, str) or not isinstance(identity, dict):
        return False
    parts = [comparison(s) for s in request.split(',')]
    names = {comparison(s) for s in [identity.get('name', ''), *identity.get('aliases', [])]}
    qualifiers = {comparison(s) for s in [identity.get('country', ''), identity.get('country_code', ''),
                                         *identity.get('qualifiers', [])] if isinstance(s, str)}
    return parts[0] in names and all(s in qualifiers for s in parts[1:])


def reusable(previous, arguments=None):
    evidence = (previous or {}).get('evidence')
    if not evidence:
        return None
    try:
        checked = min(datetime.fromisoformat(s['fetched_at']).timestamp() for s in evidence['sources'])
        if not 0 <= time.time() - checked <= EVIDENCE_TTL:
            return None
        args = arguments or previous['resolved_arguments']
        if not isinstance(args, dict):
            return None
        if not matches_location(args.get('location'), evidence['data'].get('identity')):
            return None
        # Compare the original requested local day, not merely the cached argument echo.
        from jarvis.core.adaptive import weather_check
        copied = {**evidence, 'data': {**evidence['data'], 'request': args}}
        return copied if weather_check({'arguments': args}, copied) == 'supported' else None
    except (KeyError, TypeError, ValueError):
        return None
