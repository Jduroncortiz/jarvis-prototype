"""Shared LAN operator key, never a query parameter or cookie."""
import hmac
from pathlib import Path


class AccessPolicy:
    def __init__(self, token_file, origin):
        self.token = Path(token_file).read_text(encoding="ascii").strip()
        if len(self.token) < 32 or len(self.token) > 256 or not self.token.isalnum():
            raise ValueError("Clave administrativa invalida.")
        if not origin.startswith("http://") or "/" in origin[7:]:
            raise ValueError("Origen LAN exacto requerido.")
        self.origin = origin

    def allows(self, headers, mutation=False):
        supplied = headers.get("X-Jarvis-Key", "")
        if not supplied.isascii() or not hmac.compare_digest(supplied, self.token):
            return False
        origin = headers.get("Origin")
        return (not mutation and origin is None) or origin == self.origin
