"""Portable deterministic intent adapter: no native model tool calling."""
from dataclasses import dataclass
import re

from jarvis.tools.clock import ClockTool, normalize, unsupported_live_request
from jarvis.tools.weather import weather_plan
from jarvis.tools.web import valid_url


@dataclass(frozen=True)
class ToolPlan:
    tool: str
    arguments: dict

    def document(self):
        if self.tool not in ('clock', 'weather', 'search', 'read', 'wikipedia') or not isinstance(self.arguments, dict):
            raise ValueError('Contrato de herramienta inválido.')
        if self.tool == 'clock':
            if set(self.arguments) != {'message'} or not isinstance(self.arguments['message'], str):
                raise ValueError('Argumentos de reloj inválidos.')
        elif self.tool == 'weather':
            if (not {'location', 'day_offset'} <= set(self.arguments) or set(self.arguments) - {'location', 'day_offset', 'date', 'weekday'}
                    or {'date', 'weekday'} <= set(self.arguments) or type(self.arguments['day_offset']) is not int or not 0 <= self.arguments['day_offset'] <= 7):
                raise ValueError('Argumentos de meteorología inválidos.')
            if 'date' in self.arguments:
                from datetime import date
                date.fromisoformat(self.arguments['date'])
            if 'weekday' in self.arguments and (type(self.arguments['weekday']) is not int or not 0 <= self.arguments['weekday'] <= 6):
                raise ValueError('Día inválido.')
            place = self.arguments['location']
            if place is not None and (not isinstance(place, str) or not 2 <= len(place) <= 120):
                raise ValueError('Ubicación inválida.')
        else:
            extras = {'engine','search_language','time_range'} if self.tool == 'search' else set()
            if (not {'query', 'url'} <= set(self.arguments) or set(self.arguments) - {'query', 'url'} - extras
                    or not isinstance(self.arguments['query'], str) or not 1 <= len(self.arguments['query']) <= 240):
                raise ValueError('Argumentos web inválidos.')
            if self.arguments.get('engine', 'both') not in ('both', 'bing', 'duckduckgo'):
                raise ValueError('Motor no autorizado.')
            if self.tool == 'search':
                from jarvis.tools.search_options import options
                options(self.arguments['query'], self.arguments.get('search_language'), self.arguments.get('time_range','any'))
            if self.tool == 'read':
                valid_url(self.arguments['url'])
            elif self.arguments['url'] is not None:
                raise ValueError('Solo el lector admite una URL.')
        return {'tool': self.tool, 'arguments': dict(self.arguments)}


def search_plan(message, mode, requested=False, previous=None):
    if mode == 'disabled' or (mode == 'requested' and not requested):
        return None
    from jarvis.core.request_frame import frame
    view = frame(message)
    if view.local:
        return None
    message = view.authority
    text = normalize(message).strip(' ?!\u00bf\u00a1.,')
    direct = re.search(r'https?://[^\s]+', message)
    # Intent + object/temporal scope, not a lone "actual" or "internet" keyword.
    explicit = bool(re.match(r'(?:hola[, ]+)?(?:por favor[, ]+)?(?:puedes\s+|podrias\s+)?(?:busca|buscar|consulta|consultar|investiga|encuentra|lee|resume)\b', text))
    current = bool(re.search(r'(?:ultimas\s+noticias|noticias\s+(?:sobre|de|recientes)|actualidad\s+(?:de|sobre)|novedades\s+(?:de|sobre)|'
                             r'que\s+(?:ha\s+)?(?:pasado|ocurrido|ocurre|anuncio|aprobo|publico)|que\s+esta\s+pasando|quien\s+es\s+(?:el\s+)?actual)', text))
    encyclopedia = bool(re.match(r'(?:que es|definicion de|historia de|explica que es|consulta wikipedia)\s+\S', text)) and not current
    reference = bool(re.search(r'\b(?:eso|esa|ese|sus consecuencias|esa decision|ese tema)\b', text))
    # A checked permission is not a request to search every message. In
    # particular, personal/creative conversation must not leak to a search
    # engine just because the user left the checkbox enabled.
    if not (explicit or current or direct or encyclopedia or (reference and (previous or requested))):
        return None
    if reference and not previous:
        return {'tool': 'clarification', 'reply': 'Indica la entidad o tema de la consulta; no hay una referencia web anterior en esta conversación.'}
    query = message.strip(' ?!\u00bf\u00a1.,')
    prefixes = [r'^(?:Hola[, ]+)?(?:por favor[, ]+)?(?:puedes\s+|podr[i\u00ed]as\s+)?(?:busca|buscar|consulta|consultar|investiga|encuentra)\s+',
                r'^(?:en\s+internet\s+|informaci[o\u00f3]n\s+sobre\s+)',
                r'^(?:las\s+)?(?:[u\u00fa]ltimas\s+noticias|noticias\s+(?:recientes|actuales))\s+(?:sobre\s+|de\s+)?',
                r'^(?:dime\s+|cu[e\u00e9]ntame\s+)?(?:qu[e\u00e9]\s+es\s+|definici[o\u00f3]n\s+de\s+|historia\s+de\s+)',
                r'^(?:lee|resume)\s+(?:la\s+p[a\u00e1]gina\s+)?']
    for prefix in prefixes:
        query = re.sub(prefix, '', query, flags=re.I)
    query = re.sub(r'\s+(?:por favor|gracias)$', '', query, flags=re.I)
    query = re.sub(r'[\u00bf\u00a1?!]', '', query).strip()
    if reference:
        query = str(previous)[:160] + ' ' + re.sub(r'\b(?:eso|esa|ese|sus)\b', '', query, flags=re.I)
    query = ' '.join(query.split()) or message.strip()
    if direct:
        url = direct.group(0).rstrip('.,;!?)')
        # Keep semantic restrictions, but do not send a URL to a search engine.
        query = query.replace(direct.group(0).rstrip('.,;!?)'), '').strip() or 'lee'
        if len(query) > 240:
            return {'tool': 'clarification', 'reply': 'Divide la consulta; sus restricciones superan el límite de 240 caracteres.'}
        return {'query': query, 'url': url, 'tool': 'read'}
    if len(query) > 240:
        return {'tool': 'clarification', 'reply': 'Divide la consulta; no se recortarán entidades, fechas o restricciones silenciosamente.'}
    return {'query': query, 'url': None, 'tool': 'wikipedia' if encyclopedia else 'search',
            'intent': 'current' if current else 'encyclopedia' if encyclopedia else 'general'}


class Planner:
    def __init__(self, clock=None):
        self.clock = clock or ClockTool()

    def local(self, message, previous_weather=None):
        result = self.clock.answer(message)
        if result:
            plan = ToolPlan('clock', {'message': message})
            plan.document()
            return plan, result
        weather = weather_plan(message, previous_weather)
        if weather:
            plan = ToolPlan(weather['tool'], weather['arguments'])
            plan.document()
            return plan, None
        unavailable = unsupported_live_request(message)
        return None, {'tool': 'capability-router', 'state': 'unsupported', 'reply': unavailable} if unavailable else None
