"""Fixed internal transport: browser secrets/history never enter it."""
import hashlib
import hmac
from http.client import HTTPException
import json
from pathlib import Path
import time
from uuid import uuid4
from jarvis.i18n import RESPONSE_LANGUAGE
from jarvis.tools.general import InternalConnection, fixed_addresses
from jarvis.tools.web import NetworkDeadline, WebError


def plan_query(message, mode, requested=False):
    from jarvis.tools.contracts import search_plan
    return search_plan(message, mode, requested)


class ToolsClient:
    def __init__(self, token_file, host='jarvis-tools', port=8090):
        if host not in ('jarvis-tools', '127.0.0.1'):
            raise ValueError('Endpoint tools no autorizado.')
        self.key = Path(token_file).read_text(encoding='ascii').strip()
        self.host, self.port = host, port

    def partition(self, owner):
        return hmac.new(self.key.encode(), str(owner or 'internal').encode(), hashlib.sha256).hexdigest()

    def rpc(self, path, payload, deadline):
        guard = NetworkDeadline(deadline)
        connection, response = None, None
        try:
            guard.start()
            address = '127.0.0.1' if self.host == '127.0.0.1' else fixed_addresses(deadline, None, self.host)[0]
            guard.remaining()
            connection = InternalConnection(address, guard, self.host, self.port)
            connection.request('POST', path, json.dumps(payload).encode(),
                               {'Content-Type': 'application/json', 'X-Jarvis-Key': self.key})
            response = connection.getresponse()
            guard.remaining()
            raw = bytearray()
            while True:
                guard.remaining()
                chunk = response.read1(8192)
                guard.remaining()
                if not chunk:
                    break
                raw.extend(chunk)
                if len(raw) > 65536:
                    raise WebError('tool_response_too_large')
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise WebError('invalid_tool_response')
            return response.status, result
        finally:
            guard.close()
            if response:
                response.close()
            if connection:
                connection.close()

    def cancel(self, request_id, owner):
        try:
            self.rpc('/cancel', {'partition': self.partition(owner), 'request_id': request_id}, time.monotonic()+.5)
        except (OSError, ValueError, HTTPException):
            pass  # Server deadline remains independent when cancellation cannot arrive.

    def execute(self, plan, deadline, request_id, owner, place_id=None):
        from jarvis.tools.contracts import ToolPlan
        plan = ToolPlan(plan['tool'], plan['arguments']).document()
        if place_id is not None:
            if plan['tool'] != 'weather' or type(place_id) is not int or not 0 < place_id < 2147483648:
                raise ValueError('Identidad geográfica interna no válida.')
            plan['arguments'] = {**plan['arguments'], 'place_id': place_id}
        seconds = min(20, deadline - time.monotonic() - 1)
        if seconds < 1:
            return self.failure('tool_timeout')
        try:
            status, result = self.rpc('/execute', {**plan, 'seconds': seconds, 'request_id': request_id,
                                      'partition': self.partition(owner), 'language': RESPONSE_LANGUAGE.get()}, time.monotonic()+seconds+.5)
            if not isinstance(result.get('found'), list) or not isinstance(result.get('read'), list):
                raise WebError('invalid_tool_response')
            if status != 200:
                return self.failure(next(iter(result.get('errors', [])), 'tool_unavailable'))
            return result
        except (OSError, ValueError, RecursionError, HTTPException):
            return self.failure('tool_unavailable')

    def query(self, plan, deadline, request_id=None, owner=None):
        return self.execute({'tool': plan.get('tool', 'read' if plan.get('url') else 'search'),
                             'arguments': {'query': plan['query'], 'url': plan.get('url')}},
                            deadline, request_id or str(uuid4()), owner)

    @staticmethod
    def failure(code):
        explanations = {'tool_quota_exceeded': 'Cuota de herramientas agotada; espera a la siguiente ventana.',
                        'tool_cancelled': 'Consulta cancelada; no se han obtenido datos.'}
        return {'found': [], 'read': [], 'sources': [], 'state': 'failed', 'errors': [code],
                'error': explanations.get(code, 'Herramienta no disponible o plazo agotado; no se han obtenido datos.')}
