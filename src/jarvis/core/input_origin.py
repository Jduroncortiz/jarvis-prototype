"""Optional user-reported transcription, never confidence or authority."""
from uuid import UUID
from jarvis.text import nfc


def validate(value):
    if value is None:return None
    if not isinstance(value,dict) or set(value)!={'transcription','recognition_request_id'}:
        raise ValueError('Procedencia de entrada no válida.')
    text,identifier=value['transcription'],value['recognition_request_id']
    if not isinstance(text,str) or not text.strip() or len(text.encode('utf-8'))>4096:
        raise ValueError('Transcripción no válida; máximo 4 KiB.')
    if not isinstance(identifier,str) or len(identifier)!=36 or str(UUID(identifier))!=identifier:
        raise ValueError('Identificador de transcripción no válido.')
    return {'transcription':nfc(text),'recognition_request_id':identifier}
