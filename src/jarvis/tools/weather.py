"""Open-Meteo forecasts, with local dates and no inference of missing values."""
from datetime import date as calendar_date, datetime, timedelta, timezone
import json
import math
import re
import unicodedata
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from jarvis.tools.web import WebError
from jarvis.tools.places import place, same_identity, option
from jarvis.i18n import RESPONSE_LANGUAGE, translate

TEMPORAL = r'\b(?:day after tomorrow|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday|pasado manana|manana|hoy|lunes|martes|miercoles|jueves|viernes|sabado|domingo|\d{4}-\d{2}-\d{2})\b'
WEEKDAYS = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo',
            'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
RELATIVE = {'hoy':0, 'today':0, 'manana':1, 'tomorrow':1, 'pasado manana':2, 'day after tomorrow':2}


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if not unicodedata.combining(c))


def temporal_constraint(message):
    return bool(re.search(TEMPORAL, normalized(message)))


def explicit_arguments(message):
    """Extract bounded place/time spans, not a tool choice or a geographic identity."""
    original = unicodedata.normalize('NFC', message).strip(' ?!¿¡.')
    text = normalized(original)
    temporal = TEMPORAL
    result = {}
    absolute = re.search(r'\b\d{4}-\d{2}-\d{2}\b', text)
    weekday = re.search(r'\b('+'|'.join(WEEKDAYS)+r')\b', text)
    relative = re.search(r'\b('+'|'.join(RELATIVE)+r')\b', text)
    if absolute:
        result.update(date=absolute[0], day_offset=0)
    elif weekday:
        result.update(weekday=WEEKDAYS.index(weekday[0]) % 7, day_offset=0)
    elif relative:
        result['day_offset'] = RELATIVE[relative[0]]
    # Use the last location introducer: "para mañana en Leuven" is not a city.
    matches = list(re.finditer(r'\b(?:en|para|in)\s+', original, re.I))
    if matches:
        start = matches[-1].end()
        tail = original[start:]
        time_match = re.search(TEMPORAL, normalized(tail), re.I)
        if time_match:
            tail = tail[:time_match.start()]
        tail = re.sub(r'\s+(?:el|para|de)$', '', tail, flags=re.I).strip(' ,')
        if tail and not re.fullmatch(temporal, normalized(tail)) and len(tail) <= 120:
            result['location'] = tail
    return result


def constraint_edit(message):
    """A bare entity/date edit has no new deliverable to infer; other text needs routing."""
    args = explicit_arguments(message)
    if not args:
        return None
    remaining = normalized(unicodedata.normalize('NFC', message))
    if args.get('location'):
        remaining = remaining.replace(normalized(args['location']), '')
    remaining = re.sub(TEMPORAL, '', remaining)
    remaining = re.sub(r'\b(?:y|en|para|el|de|and|in|on|for)\b|[\W_]+', '', remaining)
    return args if not remaining else None


def forecast_only(message):
    """A fully consumed forecast question, not merely the presence of arguments."""
    plan = weather_plan(message)
    if not plan:
        return False
    text = normalized(message).strip(' ?!¿¡.')
    location = plan['arguments'].get('location')
    if location:
        text = text.replace(normalized(location), ' PLACE ', 1)
    text = re.sub(TEMPORAL, ' DAY ', text)
    if re.fullmatch(r'(?:what(?:\s+is|\s+will)?\s+(?:the\s+)?weather(?:\s+be(?:\s+like)?)?|weather(?:\s+forecast)?|forecast)(?:\s+(?:in|on|for|DAY|PLACE))*\s*', text):
        return True
    return bool(re.fullmatch(
        r'(?:que\s+(?:clima|tiempo)\s+(?:hara|habra|hace)|cual\s+es\s+el\s+(?:clima|tiempo)|'
        r'(?:prevision|pronostico)(?:\s+(?:de|del)\s+(?:tiempo|clima))?|'
        r'(?:va\s+a\s+llover|llovera|hara\s+(?:frio|calor))|(?:y\s+)?DAY)'
        r'(?:\s+(?:en|para|el|de|del|DAY|PLACE))*\s*', text))


def weather_plan(message, previous=None):
    text = normalized(message).strip(' ?!\u00bf\u00a1.')
    if isinstance(previous, dict):
        choices = previous.get('choices', [])
        if any(text in (normalized(c.get('country', '')), normalized(c.get('region', '')),
                        normalized(c.get('name', ''))) for c in choices if isinstance(c, dict)):
            return {'tool': 'weather', 'arguments': {**previous['arguments'],
                    'location': previous['arguments']['location'] + ', ' + message.strip(' ?!\u00bf\u00a1.')}}
        previous = None
    relative = re.search(r'\b('+'|'.join(RELATIVE)+r')\b', text)
    follow = bool(re.fullmatch(r'(?:(?:y|and)\s+)?(?:'+'|'.join(RELATIVE)+r')', text))
    intent = follow or bool(re.search(
        r'(?:que\s+(?:clima|tiempo)\s+(?:hara|habra|hace)|(?:prevision|pronostico)\s+(?:(?:de|del)\s+)?(?:tiempo|clima)|'
        r'(?:va\s+a\s+llover|llovera|hara\s+(?:frio|calor))|(?:clima|tiempo)\s+(?:en|para|manana|hoy))', text))
    intent = intent or bool(re.search(r'\b(?:weather|forecast)\b', text))
    if not intent:
        return None
    offset = RELATIVE.get(relative.group(1) if relative else 'hoy', 0)
    explicit = explicit_arguments(message)
    location = explicit.get('location', previous if follow else None)
    if location:
        location = re.sub(r'\s+(?:pasado ma[n\u00f1]ana|ma[n\u00f1]ana|hoy)$', '', location, flags=re.I).strip()
        location = re.sub(r'\s+(?:el\s+|para\s+)?(?:lunes|martes|mi[e\u00e9]rcoles|jueves|viernes|s[a\u00e1]bado|domingo|\d{4}-\d{2}-\d{2})$', '', location, flags=re.I)
    arguments = {'location': location, 'day_offset': offset, **explicit}
    absolute = re.search(r'\b\d{4}-\d{2}-\d{2}\b', text)
    weekday = re.search(r'\b(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b', text)
    if absolute:
        arguments['date'] = absolute.group(0)
    elif weekday:
        arguments['weekday'] = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo'].index(weekday.group(0))
    return {'tool': 'weather', 'arguments': arguments}


CODES = {0: 'despejado', 1: 'principalmente despejado', 2: 'parcialmente nublado', 3: 'cubierto',
         45: 'niebla', 48: 'niebla con escarcha', 51: 'llovizna ligera', 53: 'llovizna moderada',
         55: 'llovizna intensa', 56: 'llovizna helada ligera', 57: 'llovizna helada intensa',
         61: 'lluvia ligera', 63: 'lluvia moderada', 65: 'lluvia intensa', 66: 'lluvia helada ligera',
         67: 'lluvia helada intensa', 71: 'nieve ligera', 73: 'nieve moderada', 75: 'nieve intensa',
         77: 'granos de nieve', 80: 'chubascos ligeros', 81: 'chubascos moderados',
         82: 'chubascos fuertes', 85: 'chubascos de nieve ligeros', 86: 'chubascos de nieve fuertes',
         95: 'tormenta', 96: 'tormenta con granizo ligero', 99: 'tormenta con granizo fuerte'}
FIELDS = {'temperature_2m_min': ('\u00b0C', -100, 70), 'temperature_2m_max': ('\u00b0C', -100, 70),
          'precipitation_probability_max': ('%', 0, 100), 'wind_speed_10m_max': ('km/h', 0, 500)}


def api_json(fetcher, url):
    response = fetcher.fetch(url, allowed_media=('application/json',))
    try:
        result = json.loads(response['text'])
        if not isinstance(result, dict) or result.get('error'):
            raise ValueError()
        return result
    except (ValueError, RecursionError):
        raise WebError('weather_invalid_response') from None


class Weather:
    def __init__(self, cache, now=None):
        self.cache = cache
        self.now = now or (lambda: datetime.now(timezone.utc))

    def geocode(self, location, fetcher, partition):
        names = location.split(',')
        name = names[0].strip()
        qualifiers = [normalized(part.strip()) for part in names[1:]]
        def qualified(entry):
            labels = {normalized(q) for q in entry['qualifiers']}
            return all(q in labels for q in qualifiers)
        # Country codes have a dedicated upstream field. A comma-qualified name
        # may return no results on deployed endpoints; keep qualifiers local too.
        code = names[-1].strip().upper() if len(names) > 1 and re.fullmatch(r'[A-Za-z]{2}', names[-1].strip()) else None
        parameters = {'name': name, 'count': 10, 'language': RESPONSE_LANGUAGE.get(), 'format': 'json'}
        if code:
            parameters['countryCode'] = code
        key = ('geocode-v2-'+RESPONSE_LANGUAGE.get(), location.casefold())
        document = self.cache.get(partition, key)
        if document is None:
            document = api_json(fetcher, 'https://geocoding-api.open-meteo.com/v1/search?' + urlencode(
                parameters))
            self.cache.put(partition, key, document, 86400)
        entries = document.get('results', [])
        if not isinstance(entries, list):
            raise WebError('weather_invalid_geocoding')
        choices, seen = [], set()
        for entry in entries[:10]:
            if not isinstance(entry, dict):
                continue
            entry = place(entry)
            if not entry:
                continue
            if code and entry['country_code'] != code:
                continue
            if entry['id'] in seen:
                prior = next(e for e in choices if e['id'] == entry['id'])
                if not same_identity(prior, entry):
                    raise WebError('weather_conflicting_identity')
                prior['aliases'] = list(dict.fromkeys([*prior['aliases'], entry['name']]))
                continue
            seen.add(entry['id'])
            entry['qualifiers'] = [entry['country'], entry['country_code'], str(entry.get('admin1', ''))]
            choices.append(entry)
        exact = [e for e in choices if normalized(name) in {normalized(a) for a in e['aliases']}]
        if not choices or any(e not in exact for e in choices) or not any(qualified(e) for e in choices):
            alternate = 'en' if RESPONSE_LANGUAGE.get() == 'es' else 'es'
            alias_key = ('geocode-aliases-v2-'+alternate, name.casefold(), code)
            aliases = self.cache.get(partition, alias_key)
            if aliases is None:
                aliases = api_json(fetcher, 'https://geocoding-api.open-meteo.com/v1/search?' + urlencode(
                    {**parameters, 'language': alternate}))
                self.cache.put(partition, alias_key, aliases, 86400)
            if not isinstance(aliases.get('results', []), list):
                raise WebError('weather_invalid_geocoding')
            seed = not choices
            for raw in aliases.get('results', [])[:10]:
                alias = place(raw)
                if alias and seed and alias['id'] in seen and not same_identity(next(e for e in choices if e['id'] == alias['id']), alias):
                    raise WebError('weather_conflicting_identity')
                if alias and seed and (not code or alias['country_code'] == code) and alias['id'] not in seen:
                    alias['qualifiers'] = [alias['country'], alias['country_code'], str(alias.get('admin1', ''))]
                    choices.append(alias)
                    seen.add(alias['id'])
                for entry in choices:
                    if alias and same_identity(entry, alias):
                        entry['aliases'] = list(dict.fromkeys([*entry['aliases'], alias['name']]))
                        entry['qualifiers'] += [alias['country'], str(alias.get('admin1', ''))]
            exact = [e for e in choices if normalized(name) in {normalized(a) for a in e['aliases']}]
        if qualifiers:
            choices = [e for e in choices if qualified(e)]
            exact = [e for e in exact if e in choices]
        # Approximate names, subordinate places and population never outweigh an exact identity.
        if len(exact) == 1:
            return exact[0], []
        candidates = exact or choices
        return None, [option(e, e in exact) for e in candidates[:5]]

    def execute(self, arguments, fetcher, partition):
        if (not isinstance(arguments, dict) or not {'location', 'day_offset'} <= set(arguments)
                or set(arguments) - {'location', 'day_offset', 'date', 'weekday', 'place_id'} or {'date', 'weekday'} <= set(arguments)):
            raise WebError('weather_invalid_arguments')
        location, offset = arguments['location'], arguments['day_offset']
        if type(offset) is not int or not 0 <= offset <= 7:
            raise WebError('weather_invalid_date')
        if location is None:
            return self.clarification('Indica la ciudad y, si es necesario, el país para consultar la previsión.')
        if not isinstance(location, str) or not 2 <= len(location) <= 120 or any(ord(c) < 32 for c in location):
            raise WebError('weather_invalid_location')
        if 'place_id' in arguments:
            identifier = arguments['place_id']
            if type(identifier) is not int or not 0 < identifier < 2147483648:
                raise WebError('weather_invalid_identity')
            geo = place(api_json(fetcher, 'https://geocoding-api.open-meteo.com/v1/get?' + urlencode({'id': identifier, 'language': RESPONSE_LANGUAGE.get()})))
            if not geo or geo['id'] != identifier:
                raise WebError('weather_invalid_identity')
            choices = []
        else:
            geo, choices = self.geocode(location, fetcher, partition)
        if geo is None:
            labels = '; '.join(f"{c['name']}, {c['region']}, {c['country']}" for c in choices)
            return self.clarification('Ubicación ambigua: indica ciudad y país. ' + labels if choices else 'Ubicación no encontrada; indica ciudad y país.', choices)
        alias = ('geocode-v2-'+RESPONSE_LANGUAGE.get(), f"{geo['name']}, {geo['country_code']}".casefold())
        if self.cache.get(partition, alias) is None:
            self.cache.put(partition, alias, {'results': [geo]}, 86400)
        now = self.now()
        if now.tzinfo is None:
            raise WebError('weather_invalid_clock')
        today = now.astimezone(ZoneInfo(geo['timezone'])).date()
        target = today + timedelta(days=offset)
        if 'date' in arguments:
            try:
                target = calendar_date.fromisoformat(arguments['date'])
            except (ValueError, TypeError):
                raise WebError('weather_invalid_date') from None
        if 'weekday' in arguments:
            weekday = arguments['weekday']
            if type(weekday) is not int or not 0 <= weekday <= 6:
                raise WebError('weather_invalid_date')
            target = today + timedelta(days=(weekday-today.weekday()) % 7)
        if not today <= target <= today + timedelta(days=7):
            return self.clarification('Esta herramienta ofrece previsiones desde hoy hasta 7 días; no observaciones históricas.')
        date = target.isoformat()
        url = 'https://api.open-meteo.com/v1/forecast?' + urlencode({
            'latitude': geo['latitude'], 'longitude': geo['longitude'], 'timezone': geo['timezone'],
            'start_date': date, 'end_date': date, 'daily': ','.join((*FIELDS, 'weather_code')),
            'temperature_unit': 'celsius', 'wind_speed_unit': 'kmh'})
        key = ('weather', url)
        saved = self.cache.get(partition, key)
        cached = saved is not None
        if saved is None:
            document = api_json(fetcher, url)
            saved = {'document': document, 'fetched_at': self.now().isoformat()}
        document = saved['document']
        daily, units = document.get('daily', {}), document.get('daily_units', {})
        if (document.get('timezone') != geo['timezone'] or not isinstance(daily, dict)
                or not isinstance(units, dict) or daily.get('time') != [date]):
            raise WebError('weather_invalid_date_or_timezone')
        values = {}
        for field, (unit, low, high) in FIELDS.items():
            items = daily.get(field)
            value = items[0] if isinstance(items, list) and len(items) == 1 else None
            if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high or units.get(field) != unit:
                value = None
            values[field] = value
        items = daily.get('weather_code')
        code = items[0] if isinstance(items, list) and len(items) == 1 else None
        description = translate(CODES.get(code, 'descripción no disponible') if type(code) is int else 'descripción no disponible')
        minimum, maximum = values['temperature_2m_min'], values['temperature_2m_max']
        if minimum is not None and maximum is not None and minimum > maximum:
            raise WebError('weather_invalid_temperature')
        def display(value, unit):
            return translate('no disponible') if value is None else f'{value:g} {unit}'
        label = f"{geo['name']}, {geo['country']}"
        reply = (f"Previsión para {label}, {date}: {description}. "
                 f"Mínima {display(minimum, '°C')}; máxima {display(maximum, '°C')}. "
                 f"Probabilidad máxima de precipitación {display(values['precipitation_probability_max'], '%')}; "
                 f"viento máximo {display(values['wind_speed_10m_max'], 'km/h')}. "
                 'Fuente: Open-Meteo.' + (' Datos en caché.' if cached else ''))
        if RESPONSE_LANGUAGE.get() == 'en':
            reply = (f"Forecast for {label}, {date}: {description}. "
                     f"Minimum {display(minimum, '°C')}; maximum {display(maximum, '°C')}. "
                     f"Maximum chance of precipitation {display(values['precipitation_probability_max'], '%')}; "
                     f"maximum wind {display(values['wind_speed_10m_max'], 'km/h')}. "
                     'Source: Open-Meteo.' + (' Cached data.' if cached else ''))
        result = {'tool': 'weather', 'state': 'api_data', 'reply': reply, 'found': [], 'read': [],
                  'data': {'kind': 'forecast', 'location': label, 'date': date, 'timezone': geo['timezone'],
                           'identity': {k: geo[k] for k in ('id', 'name', 'country', 'country_code', 'aliases', 'qualifiers') if k in geo},
                           'request': {k: v for k, v in arguments.items() if k != 'place_id'},
                           'values': values, 'units': {k: v[0] for k, v in FIELDS.items()}, 'description': description},
                  'weather_location': f"{geo['name']}, {geo['country_code']}", 'error': None, 'errors': [],
                  'sources': [{'url': url, 'title': 'Open-Meteo: ' + label, 'status': 'api_data',
                               'provider': 'Open-Meteo', 'date': date, 'fetched_at': saved['fetched_at'], 'cached': cached}]}
        if not cached:
            self.cache.put(partition, key, saved, 600)
        return result

    @staticmethod
    def clarification(reply, choices=None):
        if RESPONSE_LANGUAGE.get() == 'en' and reply.startswith('Ubicación ambigua: indica ciudad y país. '):
            reply = 'Ambiguous location: specify city and country. ' + reply.removeprefix('Ubicación ambigua: indica ciudad y país. ')
        return {'tool': 'weather', 'state': 'clarification', 'reply': translate(reply), 'choices': choices or [],
                'found': [], 'read': [], 'sources': [], 'error': None, 'errors': []}
