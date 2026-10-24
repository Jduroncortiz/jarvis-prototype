"""Separate user instructions from supplied data; this never grants permissions."""
from dataclasses import dataclass
import re
from jarvis.tools.clock import normalize


@dataclass(frozen=True)
class RequestFrame:
    authority: str
    local: bool = False
    supplied: bool = False
    resource: bool = False


def frame(message):
    text = normalize(message).strip(' ¿¡?!.,')
    text = re.sub(r'^(?:(?:por favor|please|puedes|podrias|can you|could you)[, ]+)+', '', text)
    operation = re.match(r'(?:lee|leer|read|traduce|traducir|translate|resume|summarize|summarise|reescribe|rewrite|corrige|correct|analiza|analyze|analyse)\b', text)
    authority, supplied = message, False
    if operation:
        # Delimited payload stays intact in the owned message, not in routing/URLs.
        cut = message.find(':')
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
    resource = bool(re.search(r'\b(?:enlace|vinculo|link|url)\b', instruction) and not local)
    return RequestFrame(authority, local, supplied, resource)
