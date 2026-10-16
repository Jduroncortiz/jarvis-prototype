"""Presentation metadata is not authored content; old rows remain immutable."""
import unicodedata


MODEL_LABEL = 'Respuesta del modelo (sin verificación externa)'
WEATHER_LABEL = 'Datos de Open-Meteo; consejo o interpretación del modelo'
LEGACY_HEADERS = (MODEL_LABEL + ':', WEATHER_LABEL + ':')


def presented(value):
    text = unicodedata.normalize('NFC', value or '')
    first, separator, rest = text.partition('\n')
    # Only a complete, exact leading line. Quotes, Markdown and mentions stay.
    if first.rstrip('\r') in LEGACY_HEADERS and (separator or text in LEGACY_HEADERS):
        return rest.strip(), first.rstrip('\r:')
    return text, None
