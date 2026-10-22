"""Need-specific age gate. Consultation time is never publication time."""
from datetime import date, datetime, timezone
import re
from jarvis.tools.clock import normalize


def policy(request, goal):
    text = normalize(request)
    if goal != 'current':
        return {'kind':'reference', 'max_age_days':None}
    if re.search(r'\b(hoy|today|ahora|now|this morning|esta manana)\b', text):
        return {'kind':'current_day', 'max_age_days':1}
    if re.search(r'\b(esta semana|this week)\b', text):
        return {'kind':'current_week', 'max_age_days':7}
    return {'kind':'recent_unspecified', 'max_age_days':30}


def accepts(source, requirement, today=None):
    maximum = requirement['max_age_days']
    if maximum is None:
        return True
    value = source.get('updated_at') or source.get('published_at') or source.get('date')
    try:
        stated = date.fromisoformat(value[:10])
        return 0 <= ((today or datetime.now(timezone.utc).date())-stated).days <= maximum
    except (TypeError, ValueError):
        return False
