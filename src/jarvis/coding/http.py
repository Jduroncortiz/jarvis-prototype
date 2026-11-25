"""Browser operations reuse Jarvis's session, Origin and CSRF boundary."""
import hmac
import os
from pathlib import Path
from jarvis.coding.policy import TaskError
from jarvis.coding.bridge import Bridge


def handle(handler, mutation=False):
    if not handler.path.startswith('/api/coding/'):
        return False
    try:
        service=getattr(handler.server,'coding',None)
        if handler.path=='/api/coding/bridge':
            if not mutation:raise TaskError('method_not_allowed',405)
            # This is an integration credential, never a substitute for browser
            # sessions. No cookie-based authentication on this endpoint.
            key_file=os.getenv('JARVIS_CODING_BRIDGE_KEY_FILE')
            if not service or not key_file:raise TaskError('bridge_not_configured',503)
            secret=Path(key_file).read_text(encoding='utf-8').strip()
            values=handler.headers.get_all('Authorization',[])
            if handler.headers.get('Cookie') or len(secret)<32 or len(values)!=1 or not values[0].isascii() or not hmac.compare_digest(values[0],'Bearer '+secret):
                raise TaskError('bridge_authentication_required',401)
            if handler.headers.get_content_type()!='application/json':raise TaskError('invalid_bridge_content_type')
            handler._send_json(Bridge(service).run(handler._read_json()))
            return True
        actor=handler._session(mutation=mutation,admin=True)
        if service is None:raise TaskError('coding_not_configured',503)
        if handler.path in ('/api/coding/pair','/api/coding/unpair'):
            if not mutation or handler._read_json()!={}:raise TaskError('invalid_pairing_request')
            bridge=Bridge(service)
            handler._send_json(bridge.issue(actor['id']) if handler.path.endswith('/pair') else bridge.unpair(actor['id']))
            return True
        parts=handler.path.strip('/').split('/')
        if parts[:3]!=['api','coding','tasks']:raise TaskError('task_not_found',404)
        if mutation:
            body=handler._read_json()
            if len(parts)==3:
                result=service.submit(actor['id'],body)
                handler._send_json(result,202)
            elif len(parts)==5 and parts[4]=='cancel' and body=={}:
                handler._send_json(service.cancel(actor['id'],parts[3]),202)
            else:raise TaskError('task_not_found',404)
        elif len(parts)==3:
            handler._send_json({'tasks':service.list(actor['id']),
                                'repositories':list(service.policy.repositories),'profiles':list(service.policy.profiles)})
        elif len(parts)==4:handler._send_json(service.get(actor['id'],parts[3]))
        else:raise TaskError('task_not_found',404)
    except TaskError as error:
        handler.close_connection=True
        handler._send_json({'error':error.code,'code':error.code},error.status)
    except (ValueError, PermissionError) as error:
        handler._failure(error)
    return True
