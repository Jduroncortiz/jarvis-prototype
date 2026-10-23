"""Technical recovery and owned evidence reuse; neither grants permissions."""
import copy
import time
from jarvis.tools.catalog import identity
from jarvis.tools.freshness import accepts, policy

WEB_GOALS = ('general','current','encyclopedia','read')
TECHNICAL = {'captcha','blocked','timeout','engine_error','cooldown'}


def source_requirement(message, initial=None):
    from jarvis.tools.contracts import search_plan
    plan = initial or search_plan(message, 'automatic')
    if not plan or plan.get('tool') not in ('read', 'search', 'wikipedia'):
        return None
    args = plan.get('arguments', plan)
    return {'kind': plan['tool'], 'url': args.get('url'), 'origin': 'user_request'}


def recovery(action, result, seen):
    if result.get('read'):
        return None
    errors = [e for e in result.get('errors', []) if isinstance(e,str)]
    failed = {e.split(':')[0] for e in errors if e.split(':')[0] in ('bing','duckduckgo') and e.split(':')[-1] in TECHNICAL}
    if action['tool'] == 'search':
        requested = action['arguments'].get('engine','both')
        if requested in failed and requested != 'both':
            other = 'bing' if requested == 'duckduckgo' else 'duckduckgo'
            candidate = {'tool':'search','arguments':{**action['arguments'],'engine':other}}
            if other not in failed and identity(candidate) not in seen:
                return candidate
        if {'bing','duckduckgo'} <= failed:
            return 'engines_unavailable'
    if errors:
        for entry in result.get('found', [])[:5]:
            if not isinstance(entry,dict) or not isinstance(entry.get('url'),str):
                continue
            if entry['url'] in result.get('read_attempted_urls', []):
                continue
            candidate = {'tool':'read','arguments':{'query':action['arguments']['query'],'url':entry['url']}}
            if identity(candidate) not in seen and entry['url'] != action['arguments'].get('url'):
                return candidate
    return None


def owned_bundle(previous, request, goal, now=None):
    now = time.time() if now is None else now
    bundle = (previous or {}).get('web_evidence')
    if goal not in WEB_GOALS or not isinstance(bundle,dict) or not 0 <= now-bundle.get('saved_at',0) <= (120 if goal == 'current' else 300):
        return None
    sources = bundle.get('sources', [])
    if not sources or any(s.get('status') != 'read' or not s.get('text') or not accepts(s,policy(request,goal)) for s in sources):
        return None
    return copy.deepcopy(bundle)
