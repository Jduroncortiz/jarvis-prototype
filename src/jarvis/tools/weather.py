"""Open-Meteo forecasts, with local dates and no inference of missing values."""
from datetime import date as calendar_date, datetime, timedelta, timezone
import json
import math
import re
import unicodedata
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from jarvis.tools.web import WebError


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if not unicodedata.combining(c))


def temporal_constraint(message):
    return bool(re.search(r'\b(?:pasado manana|manana|hoy|lunes|martes|miercoles|jueves|viernes|sabado|domingo|\d{4}-\d{2}-\d{2})\b', normalized(message)))


def weather_plan(message, previous=None):
    text = normalized(message).strip(' ?!\u00bf\u00a1.')
    if isinstance(previous, dict):
        choices = previous.get('choices', [])
        if any(text in (normalized(c.get('country', '')), normalized(c.get('region', '')),
                        normalized(c.get('name', ''))) for c in choices if isinstance(c, dict)):
            return {'tool': 'weather', 'arguments': {**previous['arguments'],
                    'location': previous['arguments']['location'] + ', ' + message.strip(' ?!\u00bf\u00a1.')}}
        previous = None
    relative = re.search(r'\b(pasado manana|manana|hoy)\b', text)
    follow = bool(re.fullmatch(r'(?:y\s+)?(?:pasado manana|manana|hoy)', text))
    intent = follow or bool(re.search(
        r'(?:que\s+(?:clima|tiempo)\s+(?:hara|habra|hace)|(?:prevision|pronostico)\s+(?:(?:de|del)\s+)?(?:tiempo|clima)|'
        r'(?:va\s+a\s+llover|llovera|hara\s+(?:frio|calor))|(?:clima|tiempo)\s+(?:en|para|manana|hoy))', text))
    if not intent:
        return None
    offset = {'hoy': 0, 'manana': 1, 'pasado manana': 2}.get(relative.group(1) if relative else 'hoy', 0)
    match = re.search(r'\b(?:en|para)\s+(.+)$', message.strip(' ?!\u00bf\u00a1.'), re.I)
    location = match.group(1).strip() if match else previous if follow else None
    if location:
        location = re.sub(r'\s+(?:pasado ma[n\u00f1]ana|ma[n\u00f1]ana|hoy)$', '', location, flags=re.I).strip()
        location = re.sub(r'\s+(?:el\s+|para\s+)?(?:lunes|martes|mi[e\u00e9]rcoles|jueves|viernes|s[a\u00e1]bado|domingo|\d{4}-\d{2}-\d{2})$', '', location, flags=re.I)
    arguments = {'location': location, 'day_offset': offset}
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
        country = None
        names = location.split(',')
        name = names[0].strip()
        if len(names) > 1:
            country = normalized(names[-1].strip())
        key = ('geocode', location.casefold())
        document = self.cache.get(partition, key)
        if document is None:
            document = api_json(fetcher, 'https://geocoding-api.open-meteo.com/v1/search?' + urlencode(
                {'name': name, 'count': 10, 'language': 'es', 'format': 'json'}))
            self.cache.put(partition, key, document, 86400)
        entries = document.get('results', [])
        if not isinstance(entries, list):
            raise WebError('weather_invalid_geocoding')
        countries = {'belgica': 'BE', 'espana': 'ES', 'francia': 'FR', 'chile': 'CL',
                     'republica dominicana': 'DO', 'reino unido': 'GB', 'estados unidos': 'US'}
        choices, seen = [], set()
        for entry in entries[:10]:
            if not isinstance(entry, dict):
                continue
            if country and country not in (normalized(str(entry.get('country', ''))),
                                            normalized(str(entry.get('admin1', ''))),
                                            str(entry.get('country_code', '')).lower()):
                if entry.get('country_code') != countries.get(country):
                    continue
            lat, lon = entry.get('latitude'), entry.get('longitude')
            if (type(lat) not in (int, float) or type(lon) not in (int, float)
                    or not math.isfinite(lat) or not math.isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180):
                continue
            try:
                ZoneInfo(entry['timezone'])
            except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError):
                continue
            identity = (round(lat, 2), round(lon, 2))
            if (identity in seen or not isinstance(entry.get('name'), str) or not isinstance(entry.get('country'), str)
                    or not 1 <= len(entry['name']) <= 120 or not 1 <= len(entry['country']) <= 120
                    or not isinstance(entry.get('country_code'), str) or not re.fullmatch('[A-Z]{2}', entry['country_code'])):
                continue
            seen.add(identity)
            choices.append(entry)
        # A unique national capital is unambiguous; never pick the first village.
        capitals = [entry for entry in choices if entry.get('feature_code') == 'PPLC']
        other_cities = [e for e in choices if e not in capitals and
                        (e.get('feature_code') == 'PPLA' or
                         (type(e.get('population')) is int and e['population'] >= 100000))]
        if len(capitals) == 1 and not other_cities:
            return capitals[0], []
        if len(choices) == 1:
            return choices[0], []
        return None, [{'name': e['name'], 'country': e['country'], 'region': e.get('admin1', '')} for e in choices[:5]]

    def execute(self, arguments, fetcher, partition):
        if (not isinstance(arguments, dict) or not {'location', 'day_offset'} <= set(arguments)
                or set(arguments) - {'location', 'day_offset', 'date', 'weekday'} or {'date', 'weekday'} <= set(arguments)):
            raise WebError('weather_invalid_arguments')
        location, offset = arguments['location'], arguments['day_offset']
        if type(offset) is not int or not 0 <= offset <= 7:
            raise WebError('weather_invalid_date')
        if location is None:
            return self.clarification('Indica la ciudad y, si es necesario, el pais para consultar la prevision.')
        if not isinstance(location, str) or not 2 <= len(location) <= 120 or any(ord(c) < 32 for c in location):
            raise WebError('weather_invalid_location')
        geo, choices = self.geocode(location, fetcher, partition)
        if geo is None:
            labels = '; '.join(f"{c['name']}, {c['region']}, {c['country']}" for c in choices)
            return self.clarification('Ubicacion ambigua: indica ciudad y pais. ' + labels if choices else 'Ubicacion no encontrada; indica ciudad y pais.', choices)
        alias = ('geocode', f"{geo['name']}, {geo['country_code']}".casefold())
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
            return self.clarification('Esta herramienta ofrece previsiones desde hoy hasta 7 dias; no observaciones historicas.')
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
        description = CODES.get(code, 'descripcion no disponible') if type(code) is int else 'descripcion no disponible'
        minimum, maximum = values['temperature_2m_min'], values['temperature_2m_max']
        if minimum is not None and maximum is not None and minimum > maximum:
            raise WebError('weather_invalid_temperature')
        def display(value, unit):
            return 'no disponible' if value is None else f'{value:g} {unit}'
        label = f"{geo['name']}, {geo['country']}"
        reply = (f"Prevision para {label}, {date}: {description}. "
                 f"Minima {display(minimum, 'grados C')}; maxima {display(maximum, 'grados C')}. "
                 f"Probabilidad maxima de precipitacion {display(values['precipitation_probability_max'], '%')}; "
                 f"viento maximo {display(values['wind_speed_10m_max'], 'km/h')}. "
                 'Fuente: Open-Meteo.' + (' Datos en cache.' if cached else ''))
        result = {'tool': 'weather', 'state': 'api_data', 'reply': reply, 'found': [], 'read': [],
                  'data': {'kind': 'forecast', 'location': label, 'date': date, 'timezone': geo['timezone'],
                           'request': dict(arguments),
                           'values': values, 'units': {k: v[0] for k, v in FIELDS.items()}, 'description': description},
                  'weather_location': f"{geo['name']}, {geo['country_code']}", 'error': None, 'errors': [],
                  'sources': [{'url': url, 'title': 'Open-Meteo: ' + label, 'status': 'api_data',
                               'provider': 'Open-Meteo', 'date': date, 'fetched_at': saved['fetched_at'], 'cached': cached}]}
        if not cached:
            self.cache.put(partition, key, saved, 600)
        return result

    @staticmethod
    def clarification(reply, choices=None):
        return {'tool': 'weather', 'state': 'clarification', 'reply': reply, 'choices': choices or [],
                'found': [], 'read': [], 'sources': [], 'error': None, 'errors': []}
