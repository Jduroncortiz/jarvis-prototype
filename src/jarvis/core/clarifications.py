"""Owned task progress, not a semantic judge or an execution permission."""
import copy
import hashlib
import re
import time
import unicodedata

from jarvis.models.errors import ModelError

LIMITS = {'clarifications': 3, 'inferences': 12, 'steps': 9, 'queries': 6}
ACTIVE_SECONDS = 240


class TaskLimit(ModelError):
    code = 'task_budget'


def fingerprint(text):
    value = ' '.join(unicodedata.normalize('NFC', text).casefold().split())
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def question(value):
    if not isinstance(value, str):
        raise ValueError('clarification_invalid')
    value = unicodedata.normalize('NFC', value)
    try:
        value.encode('utf-8')
    except UnicodeError:
        raise ValueError('clarification_encoding') from None
    if (not 1 <= len(value) <= 240 or value != value.strip()
            or any(unicodedata.category(c).startswith('C') for c in value)):
        raise ValueError('clarification_invalid')
    if (value[-1] not in '?.' or re.search(r'(\.\.\.|…)[?.]*$', value)
            or value.count('¿') != value.count('?')
            or any(value.count(a) != value.count(b) for a, b in (('(', ')'), ('[', ']')))):
        raise ValueError('clarification_incomplete')
    words = re.findall(r'[^\W\d_]+', value.casefold())
    if not words or words[-1] in {'y', 'o', 'de', 'para', 'con', 'sin', 'que', 'si', 'en', 'a', 'el', 'la', 'los', 'las', 'un', 'una'}:
        raise ValueError('clarification_incomplete')
    return value


def field_key(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        raise ValueError('clarification_field_invalid')
    value = unicodedata.normalize('NFC', value).casefold().strip()
    if not value or any(not (c.isalnum() or c in '_-:. ') for c in value):
        raise ValueError('clarification_field_invalid')
    return re.sub(r'[ _-]+', '_', value)


class Progress:
    def __init__(self, previous=None, commit=None):
        self.started = time.monotonic()
        self.commit = commit or (lambda: None)
        self.value = copy.deepcopy((previous or {}).get('progress') or {})
        self.value.setdefault('version', 1)
        self.value.setdefault('counts', dict.fromkeys(LIMITS, 0))
        self.value.setdefault('asked', [])
        self.value.setdefault('received', [])
        self.value.setdefault('attempts', [])
        if (previous or {}).get('pending') and not self.value['asked']:
            pending = previous['pending']
            self.value['asked'].append({'field': field_key(pending.get('field', 'unspecified')),
                                        'question_sha256': fingerprint(pending.get('question', '')), 'message_id': None})
            self.value['counts']['clarifications'] = max(1, self.value['counts']['clarifications'])
        # An unclean restart cannot refund an in-flight operation's reservation.
        self.base_seconds = self.value.get('active_seconds', 0)+self.value.pop('inflight_seconds', 0)

    def document(self):
        self.value['active_seconds'] = round(self.base_seconds+time.monotonic()-self.started, 6)
        return copy.deepcopy(self.value)

    def reserve(self, names, remaining=120, *, routing=False):
        if not routing and self.document()['active_seconds'] >= ACTIVE_SECONDS:
            raise TaskLimit('Presupuesto de tiempo activo de la tarea agotado.')
        if any(self.value['counts'][n] >= LIMITS[n] for n in names):
            raise TaskLimit('Presupuesto acumulado de la tarea agotado.')
        for name in names:
            self.value['counts'][name] += 1
        if 'inferences' in names or 'steps' in names:
            self.value['inflight_seconds'] = (remaining if routing else
                min(remaining, max(0, ACTIVE_SECONDS-self.document()['active_seconds'])))
        self.commit()  # Persist reservations before provider/network I/O.

    def complete(self):
        self.value.pop('inflight_seconds', None)
        self.commit()

    def receive(self, pending, message, message_id):
        digest = fingerprint(message)
        repeated = self.value.get('status') == 'no_progress' and self.value.get('last_input') == digest
        self.value['last_input'] = digest
        if pending:
            key = field_key(pending.get('field', 'unspecified'))
            if not any(r['field'] == key and r['sha256'] == digest for r in self.value['received']):
                self.value['received'] = [*self.value['received'], {'field': key, 'message_id': message_id, 'sha256': digest}][-6:]
        return repeated

    def ask(self, field, text, message_id):
        text, field = question(text), field_key(field)
        reason = None
        if any(a['field'] == field or a['question_sha256'] == fingerprint(text) for a in self.value['asked']):
            reason = 'clarification_repeated'
        elif any(r['field'] == 'unspecified' for r in self.value['received']):
            reason = 'clarification_untracked'
        elif self.value['counts']['clarifications'] >= LIMITS['clarifications']:
            reason = 'clarification_budget'
        self.value['attempts'] = [*self.value['attempts'], {'field': field, 'question_sha256': fingerprint(text),
                                   'message_id': message_id, 'reason': reason or 'new_datum'}][-6:]
        if reason:
            self.value['status'] = 'no_progress'
            return reason, text, field
        self.reserve(('clarifications',))
        self.value['asked'].append({'field': field, 'question_sha256': fingerprint(text), 'message_id': message_id})
        self.value['status'] = 'needs_clarification'
        return None, text, field
