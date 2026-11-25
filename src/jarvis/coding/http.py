"""Browser operations reuse Jarvis's session, Origin and CSRF boundary."""
from jarvis.coding.policy import TaskError


def handle(handler, mutation=False):
    if not handler.path.startswith('/api/coding/tasks'):
        return False
    try:
        actor=handler._session(mutation=mutation,admin=True)
        service=getattr(handler.server,'coding',None)
        if service is None:raise TaskError('coding_not_configured',503)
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
