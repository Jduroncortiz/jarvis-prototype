"""Separate user instructions from supplied data; this never grants permissions."""
from dataclasses import dataclass
import re
from jarvis.tools.clock import normalize


_POLITE = r'^(?:(?:por favor|please|puedes|podrias|can you|could you)[, ]+)+'


def _resource_delivery(instruction):
    """Require a delivery/localization act with a resource as its direct object."""
    instruction = re.sub(_POLITE, '', instruction)
    direct_es = (r'(?:da(?:me|nos)|dar(?:me|nos)|comparte|compartir|pasa(?:me|nos)?|'
                 r'envia(?:me|nos)?|proporciona(?:me|nos)?|facilita(?:me|nos)?|'
                 r'muestra(?:me|nos)?|busca(?:me|nos)?|encuentra(?:me|nos)?|localiza)')
    direct_en = r'(?:give|send|share|provide|show|find|locate|get)(?:\s+(?:me|us))?'
    # Indirect requests retain the delivery verb and its direct object. Do not
    # strip a wish wrapper and search the remaining topic for resource nouns.
    wish_es = r'(?:(?:me|nos)\s+gustaria|quisiera(?:mos)?|querria(?:mos)?)'
    subjunctive = (r'(?:di(?:era|ese)|comparti(?:era|ese)|'
                   r'(?:envia|proporciona|facilita|mostra|busca|encontra|localiza)(?:ra|se))s?')
    indirect_es = wish_es + r'\s+(?:que\s+(?:me|nos)\s+' + subjunctive + r'|recibir|obtener)'
    indirect_en = r'(?:i|we)\s+(?:would\s+like|want)\s+you\s+to\s+' + direct_en
    action = '(?:' + '|'.join((direct_es, direct_en, indirect_es, indirect_en)) + ')'
    determiner = r'(?:(?:un|una|unos|el|la|los|las|su|sus|ese|esa|este|esta|a|an|the|its|that|this|some|their)\s+){0,2}'
    qualifier = r'(?:(?:direct|official|public|working|download)\s+){0,2}'
    request = re.compile(r'(?:^|[.;!?]\s+|\b(?:y|and)\s+)(?:(?:por favor|please)\s+)?'
                         + action + r'\s+' + determiner + qualifier
                         + r'(?P<object>enlaces?|vinculos?|links?|urls?)\b')
    # A relational complement identifies a relationship, not a URL to locate.
    return any(m['object'].startswith('url') or not re.match(r'\s+(?:entre|between)\b', instruction[m.end():])
               for m in request.finditer(instruction))


@dataclass(frozen=True)
class RequestFrame:
    authority: str
    local: bool = False
    supplied: bool = False
    resource: bool = False


def frame(message):
    text = normalize(message).strip(' ¿¡?!.,')
    text = re.sub(_POLITE, '', text)
    operation_pattern = r'(?:lee|leer|read|traduce|traducir|translate|resume|summarize|summarise|reescribe|rewrite|corrige|correct|analiza|analyze|analyse)\b'
    operation = re.match(operation_pattern, text)
    later_operation = re.search(r'[.;!?]\s+'+operation_pattern,message,re.I) if not operation else None
    operation = operation or later_operation
    authority, supplied = message, False
    if operation:
        # Delimited payload stays intact in the owned message, not in routing/URLs.
        cut = message.find(':',later_operation.end() if later_operation else 0)
        if cut >= 0 and not message[cut:cut+3] == '://':
            authority, supplied = message[:cut], True
        else:
            payload = re.search(r'`|\n\s*>|[“‘\"]|(?<!\w)\x27', message)
            if payload:
                authority = re.sub(r'```[\s\S]*?(?:```|$)|`[^`]*(?:`|$)|“[^”]*(?:”|$)|‘[^’]*(?:’|$)|"[^"]*(?:"|$)|(?<!\w)\x27[^\x27]*(?:\x27|$)|(?:^|\n)\s*>[^\n]*', ' [texto proporcionado] ', message)
                supplied = True
    instruction = normalize(authority).strip(' ¿¡?!.,')
    source = r'\b(?:fuentes?|sources?|documentacion|documentation|paginas?|pages?|websites?)\b'
    provenance = re.search(r'\b(?:con|segun|usando|using|with|according to|based on)\b', instruction) and re.search(source, instruction)
    provenance = provenance or (re.search(r'\b(?:consulta|consultar|consult|search|busca|browse|look up)\b|\b(?:y|and)\s+(?:lee|read)\b', instruction) and re.search(source,instruction))
    external = bool(re.search(r'https?://', instruction) or provenance or not supplied and re.search(source, instruction))
    local = bool(operation and (supplied or re.search(r'\b(?:este texto|this text|texto anterior|previous text|en voz alta|aloud|read me|leeme|mi conversacion|our conversation)\b', text)) and not external)
    resource = bool(not local and _resource_delivery(instruction))
    return RequestFrame(authority, local, supplied, resource)
