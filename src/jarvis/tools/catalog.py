"""Coordinator-owned capability catalog, not authority supplied by a model."""
from jarvis.tools.contracts import ToolPlan
from jarvis.tools.general import canonical


CATALOG = {
    'clock': {'capability': 'Local time by IANA zone', 'limits': 'Known zone or clarification; no network',
              'arguments': {'message': 'str'}, 'result': {'reply': 'str', 'timezone': 'IANA'}, 'requires': [], 'seconds': 0.1},
    'weather': {'capability': 'Open-Meteo forecast and geocoding', 'limits': '0..7 local days; ambiguous places require clarification; not observations',
                'arguments': {'location': 'str|null', 'day_offset': 'int0..7', 'date?': 'ISO', 'weekday?': 'int0..6'},
                'result': {'data': 'forecast/location/date/timezone/values/units', 'sources': 'list', 'reply': 'str'}, 'requires': ['weather', 'web_permission'], 'seconds': 20},
    'search': {'capability': 'General public web search with bounded page reading', 'limits': 'No login/JS/live inventory; CAPTCHA is not bypassed',
               'arguments': {'query': 'str<=240', 'url': 'null', 'engine?': 'both|bing|duckduckgo',
                             'search_language?':'all|en|es|nl|fr|de|en-US|en-GB|es-ES|nl-BE|fr-BE; source/topic/location, not response language',
                             'time_range?':'any|day|month|year; filter hint, never proves freshness'},
               'result': {'found': 'snippets[]', 'read': 'text/date/url[]', 'errors': 'codes[]'}, 'requires': ['search', 'read', 'web_permission'], 'seconds': 20},
    'read': {'capability': 'Read public URL main content', 'limits': 'Only user or search-result URL; TLS/SSRF on each redirect; <=512KiB',
             'arguments': {'query': 'str<=240', 'url': 'authorized public URL'}, 'result': {'read': 'text/date/url[]', 'errors': 'codes[]'},
             'requires': ['read', 'web_permission'], 'seconds': 20},
    'wikipedia': {'capability': 'Spanish encyclopedic search/read', 'limits': 'Not current weather or prices',
                  'arguments': {'query': 'str<=240', 'url': 'null'}, 'result': {'found': 'list', 'read': 'list', 'errors': 'codes[]'},
                  'requires': ['search', 'web_permission'], 'seconds': 20},
}
GOALS = {'weather': {'weather'}, 'current': {'search', 'read'},
         'general': {'search', 'read'}, 'encyclopedia': {'wikipedia', 'search', 'read'},
         'read': {'read', 'search'}, 'clock': {'clock'}, 'conversation': set()}
ERRORS = ('unavailable', 'timeout', 'quota', 'ambiguous', 'invalid_arguments', 'blocked',
          'captcha', 'no_content', 'stale', 'conflict')
for definition in CATALOG.values():
    definition['errors'] = ERRORS


def validate(action, goal, allowed_urls=()):
    if not isinstance(goal, str) or goal not in GOALS or not isinstance(action, dict) or set(action) != {'tool', 'arguments'}:
        raise ValueError('invalid_plan')
    tool, args = action['tool'], action['arguments']
    # These spellings all describe absence of a tool, not a capability.
    # Accept them only for a conversational goal with no executable arguments.
    if goal == 'conversation' and (tool is None or tool in ('answer', 'none', 'conversation')) and (args is None or args == {}):
        return {'tool': 'answer', 'arguments': {}}
    if not isinstance(tool, str) or not isinstance(args, dict):
        raise ValueError('invalid_plan_types')
    if tool == 'clarify':
        from jarvis.core.clarifications import question, field_key
        if not isinstance(args, dict) or not {'question'} <= set(args) <= {'question', 'field'}:
            raise ValueError('invalid_clarification')
        return {'tool': tool, 'arguments': {**args, 'question': question(args['question']),
                                           'field': field_key(args.get('field', 'unspecified'))}}
    # Goal describes the user's need, not whether another tool call is necessary.
    if tool == 'answer' and args == {}:
        return action
    if tool not in GOALS[goal]:
        raise ValueError('tool_intent_mismatch')
    try:
        ToolPlan(tool, args).document()
    except (ValueError, TypeError):
        raise ValueError('invalid_arguments') from None
    for value in args.values():
        if isinstance(value, str) and any(ord(c) < 32 for c in value):
            raise ValueError('control_characters')
    if tool == 'read' and canonical(args['url']) not in {canonical(u) for u in allowed_urls}:
        raise ValueError('unauthorized_destination')
    return {'tool': tool, 'arguments': dict(args)}


def identity(action):
    import json
    args = dict(action['arguments'])
    for k, value in args.items():
        if isinstance(value, str):
            args[k] = canonical(value) if k == 'url' else ' '.join(value.casefold().split())
    if action['tool'] == 'search':
        args.setdefault('engine', 'both')
        from jarvis.tools.search_options import options
        args.update(options(args['query'], args.get('search_language'), args.get('time_range','any')))
    return action['tool'] + ':' + json.dumps(args, sort_keys=True, ensure_ascii=True)
