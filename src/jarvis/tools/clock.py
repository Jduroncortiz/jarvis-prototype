"""Small explicit local router. Never asks a model to select a timezone."""
from datetime import datetime, timezone
import re
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from jarvis.i18n import RESPONSE_LANGUAGE, translate


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


class ClockTool:
    def __init__(self, now=None):
        self.now = now or (lambda: datetime.now(timezone.utc))

    def answer(self, message):
        text = normalize(message)
        if not re.search(r"\b(?:que|dime|dame|cual|saber)\b.{0,30}\b(?:hora|fecha)\b|\b(?:hora|fecha)\s+(?:actual|en|de|es|hoy)\b|\b(?:what|tell|current)\b.{0,30}\b(?:time|date)\b", text):
            return None
        location = re.search(r"\b(?:en|in)\s+(.+?)\s*[?!.,]*$", message.strip(), re.I)
        place = location[1].strip(" ?!.,") if location else ""
        aliases = {"bruselas": "Europe/Brussels", "brussels": "Europe/Brussels", "madrid": "Europe/Madrid",
                   "paris": "Europe/Paris", "londres": "Europe/London", "london": "Europe/London", "utc": "UTC"}
        zone = aliases.get(normalize(place))
        if zone is None and re.fullmatch(r"(?:Africa|America|Antarctica|Arctic|Asia|Atlantic|Australia|Europe|Indian|Pacific|Etc)/[A-Za-z_+-]+(?:/[A-Za-z_+-]+)?", place):
            zone = place
        result = {"tool": "local-clock", "zone": zone, "state": "clarification",
                  "reply": "Indica una zona IANA (por ejemplo Europe/Brussels) o una ciudad reconocida como Bruselas. No puedo adivinar la ubicación."}
        if zone is None:
            return {**result, 'reply':translate(result['reply'])}
        try:
            local = self.now().astimezone(ZoneInfo(zone))
        except ZoneInfoNotFoundError:
            return {**result, "zone": None, "reply": translate("Zona no reconocida. Indica otra zona IANA, por ejemplo Europe/Brussels.")}
        wants_time, wants_date = "hora" in text or 'time' in text, "fecha" in text or 'date' in text
        value = local.strftime("%Y-%m-%d %H:%M:%S" if wants_time and wants_date else "%H:%M:%S" if wants_time else "%Y-%m-%d")
        reply = f"{value} in {zone} ({local.tzname()}). Local server clock." if RESPONSE_LANGUAGE.get() == 'en' else f"{value} en {zone} ({local.tzname()}). Reloj local del servidor."
        return {**result, "state": "done", "observed_at": local.isoformat(), "reply": reply}


def unsupported_live_request(message):
    text = normalize(message)
    if re.search(r"\b(?:precio\w*|tarifa\w*|disponibilidad|reservar|vuelos?|billetes?)\b", text) and re.search(r"\b(?:actual\w*|hoy|ahora|manana|cuanto|precio\w*|tarifa\w*|disponibilidad|reservar)\b", text):
        return "No dispongo de una fuente de precios o disponibilidad en tiempo real. Una búsqueda o Wikipedia no verifican tarifas; consulta al proveedor correspondiente."
    return None
