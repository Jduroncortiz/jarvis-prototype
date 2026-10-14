"""Internal runtime control secret. Not accepted as a browser credential."""
import hmac
from pathlib import Path
from urllib.parse import urlsplit


class AccessPolicy:
    def __init__(self, token_file, origin):
        self.token = Path(token_file).read_text(encoding="ascii").strip()
        if len(self.token) < 32 or len(self.token) > 256 or not self.token.isalnum():
            raise ValueError("Clave administrativa inválida.")
        parsed = urlsplit(origin)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise ValueError("Origen LAN exacto requerido.")
        self.origin = origin

    def allows(self, headers, mutation=False):
        supplied = headers.get("X-Jarvis-Key", "")
        if not supplied.isascii() or not hmac.compare_digest(supplied, self.token):
            return False
        origin = headers.get("Origin")
        return (not mutation and origin is None) or origin == self.origin
