"""Technical recovery and owned evidence reuse; neither grants permissions."""
import copy
import re
import time
import unicodedata
from jarvis.tools.catalog import identity
from jarvis.tools.freshness import accepts, policy

WEB_GOALS = ('general','current','encyclopedia','read')
TECHNICAL = {'captcha','blocked','timeout','engine_error','cooldown'}


def source_requirement(message):
    from jarvis.tools.contracts import search_plan
    from jarvis.tools.clock import normalize
    # A chosen search action is not proof that the user requested provenance.
    # Recognize source operations/objects, never subjects or content categories.
    from jarvis.core.request_frame import frame
    view = frame(message)
    if view.local:
        return None
    message = view.authority
    text = normalize(message).strip(' ¿¡?!.,')
    text = re.sub(r'^(?:(?:por favor|please|puedes|podrias|can you|could you)[, ]+)+', '', text)
    reading = re.match(r'(?:lee|leer|read|consulta|consultar|consult|browse)\b', text) or re.search(
        r'\b(?:y|and)\s+(?:lee|leer|read|consulta|consultar|consult)\b', text)
    searching = re.match(r'(?:busca|buscar|encuentra|find|search|look up|investiga)\b', text)
    source_object = re.search(r'\b(?:fuentes?|sources?|paginas?|pages?|documentacion|documentation|documentos?|documents?|websites?)\b', text)
    evidence = re.search(r'\b(?:con|segun|usando|using|with|from|according to|based on)\s+(?:(?:la|las|los|the|primary|primaria|oficial|official)\s+){0,3}(?:documentacion|documentation|fuentes?|sources?)\b', text)
    explicit = (reading and source_object) or (searching and source_object) or evidence or view.resource
    plan = search_plan(message, 'automatic')
    if not plan and explicit:
        plan = {'tool':'search','url':None}
    if not plan or plan.get('tool') not in ('read', 'search', 'wikipedia'):
        return None
    if plan['tool'] != 'read' and plan.get('intent') != 'current' and not explicit:
        return None
    args = plan.get('arguments', plan)
    return {'kind': plan['tool'], 'url': args.get('url'), 'origin': 'user_request', 'resource': view.resource}


def recovery(action, result, seen, required=False):
    if result.get('read'):
        return None
    errors = [e for e in result.get('errors', []) if isinstance(e,str)]
    failed = {e.split(':')[0] for e in errors if e.split(':')[0] in ('bing','duckduckgo') and e.split(':')[-1] in TECHNICAL}
    if errors:
        for entry in result.get('found', [])[:5]:
            if not isinstance(entry,dict) or not isinstance(entry.get('url'),str):
                continue
            if entry['url'] in result.get('read_attempted_urls', []):
                continue
            candidate = {'tool':'read','arguments':{'query':action['arguments']['query'],'url':entry['url']}}
            if identity(candidate) not in seen and entry['url'] != action['arguments'].get('url'):
                return candidate
    if action['tool'] == 'search':
        # With no external obligation, an empty result may be a wrongly chosen
        # tool for a conversational request. Preserve semantic reclassification.
        requested = action['arguments'].get('engine','both')
        if not required and requested == 'both' and not {'bing','duckduckgo'} <= failed:
            return None
        attempted = set(result.get('engines_selected', [])) | set(result.get('engines_attempted', []))
        attempted.update(('bing','duckduckgo') if requested == 'both' else (requested,))
        for other in ('bing','duckduckgo'):
            candidate = {'tool':'search','arguments':{**action['arguments'],'engine':other}}
            if other not in attempted and identity(candidate) not in seen:
                return candidate
        return 'engines_unavailable' if failed else 'no_search_content'
    return None


def required_action(requirement, message, reference=None):
    """Repair a non-executing answer, not permissions or an already attempted lookup."""
    from jarvis.core.request_frame import frame
    view = frame(message)
    if view.local:
        return None
    from jarvis.i18n import RESPONSE_LANGUAGE
    from jarvis.tools.clock import normalize
    def clarify(field, spanish, english):
        return {'tool':'clarify','arguments':{'field':field,
                'question':english if RESPONSE_LANGUAGE.get()=='en' else spanish}}
    # Only whitespace/NFC is changed. A noun or sentence boundary cannot tell
    # us which surrounding words are constraints rather than politeness.
    query = ' '.join(unicodedata.normalize('NFC',view.authority).split())
    if requirement.get('resource') and re.search(
            r'\b(?:eso|ese|esa|esos|esas|ello|dicho|dicha|su|sus|it|its|that|those|them|their|same)\b', normalize(query)):
        if not isinstance(reference,str) or not reference.strip():
            return clarify('resource.reference',
                '¿A qué recurso o tema te refieres? Indica la entidad y las restricciones necesarias.',
                'Which resource or topic do you mean? Specify the entity and necessary constraints.')
        # One server-owned resource scope, never the full history or an
        # assistant/model guess. Keep the current literal instruction last.
        query = reference+' '+query
    if not 1 <= len(query) <= 240:
        return clarify('resource.query_length',
            '¿Puedes dividir la consulta o reformularla en hasta 240 caracteres conservando sus restricciones?',
            'Can you split or rephrase the query within 240 characters while preserving its constraints?')
    url = requirement.get('url')
    return {'tool':'read' if url else 'search','arguments':{'query':query,'url':url}}


def owned_bundle(previous, request, goal, now=None):
    now = time.time() if now is None else now
    bundle = (previous or {}).get('web_evidence')
    if goal not in WEB_GOALS or not isinstance(bundle,dict) or not 0 <= now-bundle.get('saved_at',0) <= (120 if goal == 'current' else 300):
        return None
    sources = bundle.get('sources', [])
    if not sources or any(s.get('status') != 'read' or not s.get('text') or not accepts(s,policy(request,goal)) for s in sources):
        return None
    return copy.deepcopy(bundle)
