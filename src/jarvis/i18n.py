"""Request-scoped language, never a transformation of model or saved content."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from functools import lru_cache
import inspect
import json
from pathlib import Path
import re
import unicodedata

LANGUAGES = ('es', 'en')
RESPONSE_LANGUAGE = ContextVar('response_language', default='es')
CATALOG_PATH = Path(__file__).resolve().parents[2] / 'config' / 'i18n-en.json'


def language(value):
    if value not in LANGUAGES:
        raise ValueError('Idioma no admitido.')
    return value


@contextmanager
def using(value):
    token = RESPONSE_LANGUAGE.set(language(value))
    try:
        yield
    finally:
        RESPONSE_LANGUAGE.reset(token)


def effective(default, message=None):
    # Only explicit language instructions, not topic classification. The full
    # user instruction still reaches the provider (including other languages).
    if isinstance(message, str):
        text = unicodedata.normalize('NFC', message).casefold()
        choices = list(re.finditer(r'\b(?:responde|contesta|escribe|traduce|respond|answer|write|translate)\b[^.!?\n]{0,70}?\b(?:en|al|a|in|into|to)\s+(español|castellano|spanish|inglés|english)\b', text))
        if choices:
            return 'en' if choices[-1][1] in ('inglés', 'english') else 'es'
    return language(default)


@lru_cache(maxsize=1)
def catalog():
    return json.loads(CATALOG_PATH.read_text(encoding='utf-8'))


def translate(text, locale=None):
    if (locale or RESPONSE_LANGUAGE.get()) != 'en' or not isinstance(text, str):
        return text
    text = unicodedata.normalize('NFC', text)
    if text in catalog():
        return catalog()[text]
    prefix = 'No pude verificar una respuesta completa: '
    if text.startswith(prefix):
        reason, separator, suffix = text[len(prefix):].partition('.')
        return 'I could not verify a complete answer: '+catalog().get(reason, reason)+separator+(' '+translate(suffix.strip(), 'en') if suffix.strip() else '')
    return text


def response_scope(method):
    """Resolve per owner before running the entire synchronous turn/generator."""
    signature = inspect.signature(method)
    def locale(args, kwargs):
        values = signature.bind(*args, **kwargs).arguments
        sessions = args[0]
        owner = values.get('owner')
        prefs = sessions.auth.languages(owner) if sessions.auth else {'response': 'es'}
        return effective(prefs['response'], values.get('message'))
    if inspect.isgeneratorfunction(method):
        @wraps(method)
        def generator(*args, **kwargs):
            with using(locale(args, kwargs)):
                yield from method(*args, **kwargs)
        return generator
    @wraps(method)
    def call(*args, **kwargs):
        with using(locale(args, kwargs)):
            return method(*args, **kwargs)
    return call
