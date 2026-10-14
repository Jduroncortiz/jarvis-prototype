"""Geographic identity and name comparison; comparison text is never displayed."""
import math
import re
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def comparison(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold())
                   if not unicodedata.combining(c)).strip(' ¿?¡!.')


def place(entry):
    if not isinstance(entry, dict) or type(entry.get('id')) is not int or entry['id'] <= 0:
        return None
    for key in ('name', 'country', 'country_code', 'timezone', 'feature_code'):
        if not isinstance(entry.get(key), str) or not 1 <= len(entry[key]) <= 120 or any(ord(c) < 32 for c in entry[key]):
            return None
    if not re.fullmatch('[A-Z]{2}', entry['country_code']):
        return None
    # Populated places only, not roads, buildings, abandoned or historical places.
    if entry['feature_code'] not in ('PPL', 'PPLA', 'PPLA2', 'PPLA3', 'PPLA4', 'PPLA5', 'PPLC', 'PPLX', 'PPLL'):
        return None
    for key, limit in (('latitude', 90), ('longitude', 180)):
        value = entry.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or not -limit <= value <= limit:
            return None
    try:
        ZoneInfo(entry['timezone'])
    except (ValueError, ZoneInfoNotFoundError):
        return None
    return {**entry, 'name': unicodedata.normalize('NFC', entry['name']),
            'country': unicodedata.normalize('NFC', entry['country']), 'aliases': [entry['name']]}


def same_identity(left, right):
    return all(left.get(k) == right.get(k) for k in (
        'id', 'country_code', 'latitude', 'longitude', 'feature_code', 'timezone',
        'admin1_id', 'admin2_id', 'admin3_id', 'admin4_id'))


def option(entry, exact):
    return {'name': entry['name'], 'country': entry['country'], 'region': entry.get('admin1', ''),
            'aliases': entry['aliases'], 'qualifiers': entry.get('qualifiers', []),
            'country_code': entry['country_code'], 'place_id': entry['id'], 'timezone': entry['timezone'],
            'match': 'exact_or_alias' if exact else 'approximate',
            'place_type': 'subordinate' if entry['feature_code'] == 'PPLX' else 'populated_place'}
