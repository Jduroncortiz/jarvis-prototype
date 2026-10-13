from http.client import HTTPConnection, HTTPException
import hashlib
import hmac
import json
from pathlib import Path
import re
import socket
import threading
import time


def plan_query(message, mode, requested=False):
    if mode == "disabled":
        return None
    if mode == "requested" and not requested:
        return None
    if mode == "automatic" and not (requested or re.search(r"\b(busca|buscar|internet|actual|actuales|noticias|precio|fuentes)\b|https?://", message, re.I)):
        return None
    match = re.search(r"https?://[^\s]+", message)
    # Only the current user turn, NEVER entire history or a model-generated query.
    query = re.sub(r"^(?:busca|buscar|consulta)\s+(?:(?:en\s+internet|informacion\s+sobre)\s+)?", "", message.strip(), flags=re.I)
    return {"query": query[:240], "url": match.group(0).rstrip(".,;!?)") if match else None}


class ToolsClient:
    def __init__(self, token_file, host="jarvis-tools", port=8090):
        if host not in ("jarvis-tools", "127.0.0.1"):
            raise ValueError("Endpoint tools no autorizado.")
        self.key = Path(token_file).read_text(encoding="ascii").strip()
        self.host, self.port = host, port

    def partition(self, owner):
        return hmac.new(self.key.encode(), str(owner or 'internal').encode(), hashlib.sha256).hexdigest()

    def cancel(self, request_id, owner):
        connection = HTTPConnection(self.host, self.port, timeout=.5)
        try:
            connection.request('POST', '/cancel', json.dumps({'partition': self.partition(owner),
                               'request_id': request_id}).encode(),
                               {'Content-Type': 'application/json', 'X-Jarvis-Key': self.key})
            response = connection.getresponse()
            response.read(4096)
        except (OSError, HTTPException):
            pass  # The service also enforces its absolute deadline.
        finally:
            connection.close()

    def execute(self, plan, deadline, request_id, owner):
        seconds = min(20, deadline - time.monotonic() - 1)
        if seconds < 1:
            return self.failure('tool_timeout')
        connection = HTTPConnection(self.host, self.port, timeout=2)
        active_socket = [None]
        def abort():
            if active_socket[0] is not None:
                try:
                    active_socket[0].shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            connection.close()
        timer = threading.Timer(seconds + .5, abort)
        timer.name = 'jarvis-tools-client-deadline'
        timer.daemon = True
        timer.start()
        try:
            connection.connect()
            active_socket[0] = connection.sock
            connection.sock.settimeout(seconds + .5)
            connection.request('POST', '/execute', json.dumps({**plan, 'seconds': seconds,
                               'request_id': request_id, 'partition': self.partition(owner)}).encode(),
                               {'Content-Type': 'application/json', 'X-Jarvis-Key': self.key})
            response = connection.getresponse()
            raw = response.read(65537)
            result = json.loads(raw)
            if len(raw) > 65536 or not isinstance(result, dict) or not isinstance(result.get('found'), list) or not isinstance(result.get('read'), list):
                raise ValueError()
            if response.status != 200:
                return self.failure(next(iter(result.get('errors', [])), 'tool_unavailable'))
            return result
        except (OSError, ValueError, RecursionError, HTTPException):
            return self.failure('tool_unavailable')
        finally:
            timer.cancel()
            timer.join()
            connection.close()

    @staticmethod
    def failure(code):
        return {'found': [], 'read': [], 'sources': [], 'state': 'failed', 'errors': [code],
                'error': 'Herramienta no disponible o plazo agotado; no se han obtenido datos.'}

    def query(self, plan, deadline):
        seconds = min(20, deadline - time.monotonic() - 1)
        if seconds < 1:
            return {"found": [], "read": [], "errors": ["web_timeout"], "error": "Sin tiempo para consulta web."}
        connection = HTTPConnection(self.host, self.port, timeout=2)
        active_socket = [None]
        def abort():
            if active_socket[0] is not None:
                try:
                    active_socket[0].shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            connection.close()
        timer = threading.Timer(seconds+1, abort)
        timer.daemon = True
        timer.start()
        try:
            connection.connect()
            active_socket[0] = connection.sock
            connection.sock.settimeout(seconds+1)
            connection.request("POST", "/query", json.dumps({**plan, "seconds": seconds}).encode(),
                               {"Content-Type": "application/json", "X-Jarvis-Key": self.key})
            response = connection.getresponse()
            raw = response.read(65537)
            if response.status != 200 or len(raw) > 65536:
                raise ValueError()
            result = json.loads(raw)
            if not isinstance(result, dict) or not isinstance(result.get("found"), list) or not isinstance(result.get("read"), list):
                raise ValueError()
            return result
        except (OSError, ValueError, RecursionError, HTTPException):
            return {"found": [], "read": [], "errors": ["web_unavailable"], "error": "Busqueda o lectura no disponible; sin fuentes inventadas."}
        finally:
            timer.cancel()
            timer.join()
            connection.close()
