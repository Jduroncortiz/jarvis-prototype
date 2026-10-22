"""Bounded retrieval preferences, independent of response locale."""
import re
import threading
import time
from jarvis.tools.clock import normalize

LANGUAGES = ('all', 'en', 'es', 'nl', 'fr', 'de', 'en-US', 'en-GB', 'es-ES', 'nl-BE', 'fr-BE')
RANGES = ('any', 'day', 'month', 'year')


def options(query, language=None, time_range='any'):
    if not isinstance(query, str):
        raise ValueError('invalid_query')
    if language is None:
        words = set(re.findall(r'[a-z]+', normalize(query)))
        signals = {'en': {'the','with','running','documentation','official','latest','cancellation','compare'},
                   'es': {'que','sobre','documentacion','noticias','oficial','compara','para'},
                   'nl': {'het','van','voor','vandaag','nieuws'},
                   'fr': {'les','avec','pour','actualites','demain'},
                   'de': {'und','fur','heute','nachrichten','der'}}
        scores = sorted(((len(words & v), k) for k,v in signals.items()), reverse=True)
        language = scores[0][1] if scores[0][0] and scores[0][0] > scores[1][0] else 'all'
    if language not in LANGUAGES or time_range not in RANGES:
        raise ValueError('invalid_search_options')
    return {'search_language':language, 'time_range':time_range}


class EngineHealth:
    """Only technical status/timestamps cross owners, never queries or evidence."""
    def __init__(self, clock=time.monotonic):
        self.clock, self.lock, self.until = clock, threading.Lock(), {}

    def available(self, requested):
        names = ('duckduckgo','bing') if requested == 'both' else (requested,)
        with self.lock:
            return tuple(n for n in names if self.until.get(n, 0) <= self.clock())

    def observe(self, names, errors):
        with self.lock:
            for name in names:
                if any(e.startswith(name+':') and e.split(':')[-1] in ('captcha','timeout','blocked','engine_error') for e in errors):
                    self.until[name] = self.clock()+60
                else:
                    self.until.pop(name, None)
