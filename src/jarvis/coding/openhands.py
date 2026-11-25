"""Bounded adapter for OpenHands f4bfa7f (image digest recorded in docs).

Only one configured numeric host endpoint. No redirects, provider URLs, Docker
socket, arbitrary proxies or credentials in diagnostics. TLS uses system/CA trust.
"""
import http.client
import ipaddress
import json
import ssl
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from jarvis.coding.policy import TaskError
from jarvis.tools.web import NetworkDeadline


def uid(value):
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise TaskError('invalid_provider_id',502) from None


class OpenHands:
    def __init__(self, origin, key_file, ca_file=None):
        p = urlsplit(origin)
        try:
            address = ipaddress.ip_address(p.hostname)
        except ValueError:
            raise TaskError('numeric_openhands_host_required') from None
        if p.scheme not in ('http','https') or p.path not in ('','/') or p.username or p.query or p.fragment or not address.is_private or address.is_unspecified or address.is_multicast:
            raise TaskError('invalid_openhands_origin')
        self.origin, self.key_file, self.ca_file = p, key_file, ca_file

    def request(self, method, path, body=None, max_bytes=262144):
        p = self.origin
        guard = NetworkDeadline(time.monotonic()+5).start()
        adapter = self
        class Connection(http.client.HTTPConnection):
            def connect(self):
                import socket
                self.sock = socket.socket(socket.AF_INET6 if ':' in p.hostname else socket.AF_INET, socket.SOCK_STREAM)
                guard.track(self.sock)
                self.sock.settimeout(guard.remaining())
                self.sock.connect((p.hostname, p.port or (443 if p.scheme=='https' else 80)))
                if p.scheme == 'https':
                    self.sock = guard.wrap_tls(ssl.create_default_context(cafile=adapter.ca_file), self.sock, p.hostname)
                    self.sock.do_handshake()
                guard.remaining()
        connection = Connection(p.hostname, p.port or (443 if p.scheme=='https' else 80))
        try:
            key = Path(self.key_file).read_text(encoding='utf-8').strip()
            if not key or len(key)>4096 or any(c.isspace() for c in key):
                raise TaskError('invalid_openhands_key',503)
            raw = json.dumps(body).encode() if body is not None else None
            connection.request(method, path, raw, {'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept-Encoding':'identity'})
            response = connection.getresponse()
            if response.status in (402,429):
                raise TaskError('provider_quota_exhausted',503)
            if response.status >= 400 or response.status < 200 or response.status >= 300:
                raise TaskError('provider_http_'+str(response.status),502)
            if response.status == 204:
                return {}
            if response.headers.get_content_type() != 'application/json' or response.getheader('Content-Encoding','identity') != 'identity':
                raise TaskError('provider_invalid_response',502)
            raw = bytearray()
            while True:
                guard.remaining()
                part = response.read1(8192)
                if not part:
                    break
                raw.extend(part)
                if len(raw)>max_bytes:
                    raise TaskError('provider_response_too_large',502)
            guard.remaining()
            return json.loads(raw)
        except TaskError:
            raise
        except (OSError, ValueError, http.client.HTTPException):
            raise TaskError('provider_disconnected',503) from None
        finally:
            connection.close()
            guard.close()

    def preflight(self, profile):
        settings = self.request('GET','/api/v1/settings')
        agent = settings.get('agent_settings',{})
        llm = agent.get('llm',{})
        if settings.get('sandbox_grouping_strategy') != 'NO_GROUPING':
            raise TaskError('dedicated_sandbox_required',503)
        if agent.get('kind') not in (None,'openhands') or llm.get('model') != profile['model'] or llm.get('base_url','').rstrip('/') != profile['base_url'].rstrip('/'):
            raise TaskError('runtime_profile_not_confirmed',503)
        # Egress is separately enforced by the sandbox/network boundary, not
        # a belief that inspecting settings prohibits agent-written HTTP.
        return {'model':llm['model'],'base_url':llm['base_url']}

    def create(self, task):
        instruction = ('Work only on branch '+task['task_branch']+' starting from '+task['base_branch']+
                       '. No merge, deployment or billing changes. Keep execution, changes and tests separate. '
                       'Write .jarvis/result.json with version=1, task_id='+task['id']+
                       ', repository, branch, base_sha, revision, changed_files, commits and tests '
                       '(command array, exit_status integer, revision). Do not claim tests not run.\n'+task['instruction'])
        return self.request('POST','/api/v1/app-conversations',{
            'conversation_id':task['conversation_id'],'selected_repository':task['repository'],
            'selected_branch':task['base_branch'],'public':False,
            'title':'Jarvis '+task['id'], 'initial_message':{'role':'user','content':[{'type':'text','text':instruction}]}})

    def start(self, identifier):
        return self._one(self.request('GET','/api/v1/app-conversations/start-tasks?'+urlencode({'ids':uid(identifier)})))

    def conversation(self, identifier):
        return self._one(self.request('GET','/api/v1/app-conversations?'+urlencode({'ids':uid(identifier)})))

    @staticmethod
    def _one(items):
        if not isinstance(items,list) or len(items)!=1 or not isinstance(items[0],dict):
            raise TaskError('provider_record_unavailable',503)
        return items[0]

    def events(self, identifier, cursor):
        query={'limit':20}
        if cursor:
            query['page_id']=cursor
        page=self.request('GET','/api/v1/conversation/'+uid(identifier)+'/events/search?'+urlencode(query))
        if not isinstance(page,dict) or not isinstance(page.get('items'),list) or len(page['items'])>20:
            raise TaskError('provider_invalid_events',502)
        return page

    def cancel(self, task, conversation):
        sandbox = conversation.get('sandbox_id')
        if not isinstance(sandbox,str) or not sandbox or len(sandbox)>100 or not all(c.isalnum() or c in '-_' for c in sandbox):
            raise TaskError('sandbox_identity_unavailable',503)
        page=self.request('GET','/api/v1/app-conversations/search?'+urlencode({'sandbox_id__eq':sandbox,'include_sub_conversations':'true','limit':2}))
        items=page.get('items',[])
        if page.get('next_page_id') or len(items)!=1 or uid(items[0].get('id'))!=task['conversation_id']:
            raise TaskError('shared_sandbox_cancellation_refused',409)
        return self.request('POST','/api/v1/sandboxes/'+sandbox+'/pause')

    def result(self, task, repo):
        # Optional, fixed server-owned workspace root. Never a browser file path.
        root=repo.get('workspace')
        if not isinstance(root,str) or not root.startswith('/workspace/') or '..' in root.split('/'):
            raise TaskError('result_workspace_not_configured',503)
        raw=self.request('GET','/api/v1/app-conversations/'+uid(task['conversation_id'])+'/file?'+urlencode({'file_path':root.rstrip('/')+'/.jarvis/result.json'}))
        if not isinstance(raw,str) or len(raw.encode())>32768 or not raw:raise TaskError('result_unavailable',503)
        try:return json.loads(raw)
        except ValueError:raise TaskError('result_invalid_json',502) from None
