"""Separate user instructions from supplied data; this never grants permissions."""
from dataclasses import dataclass
import re
from jarvis.tools.clock import normalize


_POLITE = r'^(?:(?:por favor|please|puedes|podrias|can you|could you)[, ]+)+'


def _resource_requests(instruction):
    """Separate the delivery's resource object from its target and other clauses."""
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
                         + action + r'\s+(?P<determiner>' + determiner + ')' + qualifier
                         + r'(?P<object>enlaces?|vinculos?|links?|urls?)\b')
    # A relational complement identifies a relationship, not a URL to locate.
    for match in request.finditer(instruction):
        if match['object'].startswith('url') or not re.match(r'\s+(?:entre|between)\b', instruction[match.end():]):
            yield {'prefix':instruction[:match.start()].strip(' .;!?,'),
                   'determiner':match['determiner'], 'target':instruction[match.end():].strip(' .;!?,')}


_REFERENCE = r'(?:eso|ese|esa|estos?|estas?|esos?|esas?|ello|dicho|dicha|su|sus|it|its|that|this|those|these|them|their|same)\b'


def _reference_head(text):
    return re.match(r'(?:(?:el|la|los|las|the|a|an)\s+)*'
                    r'(?:(?:uno|una|unos|unas|one|some|any)\s+(?:de|of)\s+)?'+_REFERENCE,text.strip())


def _named_complement(text):
    for match in re.finditer(r'\b(?:de|of|sobre|about)\s+(?:(?:el|la|los|las|the|a|an)\s+)*',text):
        noun = text[match.end():]
        if (not _reference_head(noun) and not re.match(r'(?:no|not|sin|without)\b',noun)
                and re.search(r'[^\W\d_]',noun)):
            return True
    return False


def _local_topic(prefix):
    if _named_complement(prefix):
        return True
    # A topical label or versioned name is independent of an anaphoric target.
    # Language/date/urgency clauses alone do not supply such a subject.
    if re.fullmatch(r'[^\W\d_][\w+-]*',prefix) and prefix not in ('please','gracias','thanks'):
        return True
    for match in re.finditer(r'\b[^\W\d_][\w+-]*\s+\d{1,3}(?:\.\d+)+\b',prefix):
        if not re.search(r'\b(?:no|not|sin|without)\s*$',prefix[:match.start()]):
            return True
    return False


def needs_resource_reference(authority):
    """Only an anaphoric target needs old scope; other pronouns do not prove it."""
    instruction = normalize(authority).strip(' ¿¡?!.,')
    for request in _resource_requests(instruction):
        if _local_topic(request['prefix']):
            continue
        tail = request['target']
        target = re.match(r'(?:(?:de|of|from)\s+.+?\s+)?(?:a|al|to|for)\s+(.+)',tail)
        target = target or re.match(r'(?:de|of)\s+(.+)',tail)
        head = _reference_head(target[1]) if target else _reference_head(request['determiner'])
        if not head:
            continue  # A relative clause after link ("that explains...") is not a target.
        phrase = target[1][head.end():] if target else tail
        # A nominal complement can identify the subject in this same request:
        # "that manual about SQLite" differs from "that manual".
        if _named_complement(phrase):
            continue
        return True
    return False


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
    resource = bool(not local and any(_resource_requests(instruction)))
    return RequestFrame(authority, local, supplied, resource)
