"""Cheap speech-act routing for authored text; never a network permission.

Unknown requests still use the adaptive coordinator. Pending tool workflows are
preserved unless the user explicitly starts a different authored request.
"""
import re

from jarvis.tools.clock import normalize
from jarvis.presentation import presented


HEADERS = ('Respuesta del modelo (sin verificación externa):\n',
           'Datos de Open-Meteo; consejo o interpretación del modelo:\n')


def response_text(value):
    return presented(value)[0].strip()


def resumable(row):
    return bool(row and row.get('role') == 'assistant'
                and row.get('finish_reason') in ('length', 'timeout')
                and response_text(row.get('content')))


def starts_new_request(message):
    """Conservative explicit discourse boundary, not universal topic detection."""
    text = normalize(message).strip(' ¿¡?!.,')
    marker = re.match(r'^(?:ahora|now|cambia de tema|change the subject)[, :]+', text)
    if not marker:
        return False
    rest = text[marker.end():]
    if re.search(r'\b(?:eso|esa|ese|ello|anterior|mismo|misma|otra|otro|version|final|continuacion|previous|same|another|it|that)\b', rest):
        return False
    return bool(re.match(r'(?:escribe|redacta|inventa|crea|propon|traduce|explica|write|draft|invent|create|propose|translate|explain)\s+\S', rest))


def greeting(message):
    """Only a complete greeting, never a prefix of a substantive request."""
    text = normalize(message).strip(' ¿¡?!.,')
    start = re.match(r'(?:hola|buenos dias|buenas tardes|buenas noches|hello|hi|hey|good morning|good afternoon|good evening)\b',text)
    if not start:
        return False
    tail = text[start.end():]
    # Optional comma-delimited vocative. Never rewrite the stored transcript or
    # interpret an addressed name as an alias of Jarvis.
    tail = re.sub(r'^\s*,?\s*[^\W\d_]{1,32}\s*,(?=\s*[¿?¡!]*\s*(?:que|como|how|si|yes)\b)', ' ', tail)
    rest = re.sub(r'[^\w\s]', ' ', tail).split()
    if not rest:
        return True
    # A bounded courtesy clause, not an arbitrary suffix after "hello".
    courtesy = {'que','tal','como','estas','esta','estais','va','van','todo','te','encuentras','hoy','si','yes',
                'how','are','you','doing','is','everything','going','today'}
    return len(rest)<=10 and bool({'que','como','how'} & set(rest)) and set(rest)<=courtesy


def authored_route(message, conversation, initial=None, selected=None):
    if initial or selected:
        return None
    from jarvis.core.request_frame import frame
    view = frame(message)
    from jarvis.core.web_resolution import source_requirement
    if source_requirement(message):
        return None
    if view.local:
        return 'authored_request'
    text = normalize(message).strip(' ¿¡?!.,')
    # Retrieval intent wins even inside a writing request. A checked permission
    # alone is not an instruction to send private writing to a search engine.
    if re.search(r'https?://|\b(?:busca|buscar|consulta|consultar|investiga|search|look up|browse)\b|'
                 r'\b(?:en internet|on the web|fuentes actuales|current sources|ultimas noticias)\b', text):
        return None
    text = re.sub(r'^(?:(?:ahora|now|por favor|please)[, :]+)+', '', text)
    authored = bool(re.match(r'(?:escribe|redacta|inventa|crea|propon|traduce|reescribe|write|draft|invent|create|propose|translate|rewrite)\b', text))
    pending = (conversation.get('task_context') or {}).get('pending')
    if greeting(message) and not pending:
        return 'greeting'
    new_request = starts_new_request(message)
    if pending and not new_request:
        return None
    last = next((m for m in reversed(conversation.get('messages', [])) if m['role'] == 'assistant'), None)
    if new_request and last and response_text(last.get('content')):
        return 'new_conversation_request'
    if authored and last and response_text(last.get('content')):
        return 'authored_request'
    if not last or not response_text(last.get('content')):
        return None
    run = next((r['evidence'] for r in reversed(conversation.get('web_runs', []))
                if r['request_id'] == last.get('request_id')), {})
    counts = run.get('resolution', {}).get('counts', {})
    generated = (run.get('resolution', {}).get('origin') == 'provider_output'
        or any(entry.get('kind') == 'generation_budget'
               for entry in run.get('resolution', {}).get('trace', [])))
    conversational = (run.get('route', {}).get('kind') == 'conversation'
        or (run.get('tool') == 'adaptive' and not counts.get('steps', 0)
            and not counts.get('queries', 0) and not run.get('sources')
            and generated
            and last.get('finish_reason') in ('stop', 'length', 'timeout')))
    if not conversational:
        return None
    if re.match(r'(?:hazl[oa]|ajusta|modifica|corrige|abrevia|amplia|make it|adjust|modify|correct|shorten|expand)\b', text) or re.match(r'(?:correccion|correction)\s*:', text):
        return 'authored_followup'
    if re.fullmatch(r'(?:con mas detalle|in more detail|more detail)(?:,? por favor|,? please)?', text):
        return 'authored_followup'
    if re.fullmatch(r'(?:muchas )?gracias(?: por .{1,80})?|thanks(?: a lot)?|thank you', text):
        return 'acknowledgement'
    # An earlier answer is context, not a permanent routing decision. Unknown
    # turns (including corrections/identification) must be assessed again.
    return None
