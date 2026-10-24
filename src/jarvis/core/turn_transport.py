"""Bounded HTTP subscriptions; persisted turns, not sockets, own execution."""
from collections import deque, OrderedDict
import contextvars
import hashlib
import json
import logging
import threading
import time
from uuid import uuid4

from jarvis.models.errors import ModelBusy, ModelError
from jarvis.text import nfc

LOGGER = logging.getLogger('jarvis.transport')


class TurnChannel:
    def __init__(self):
        self.condition = threading.Condition()
        self.events = deque(maxlen=256)
        self.sequence = 0
        self.bytes = 0
        self.done = False
        self.error = None
        self.thread = None

    def publish(self, event):
        with self.condition:
            size = len(json.dumps(event, ensure_ascii=False).encode())
            if size > 262144:
                event = {'type':'reconcile', 'reason':'event_limit'}
                size = len(json.dumps(event, ensure_ascii=False).encode())
            while self.events and (len(self.events) >= 256 or self.bytes + size > 262144):
                _, previous = self.events.popleft()
                self.bytes -= len(json.dumps(previous, ensure_ascii=False).encode())
            self.sequence += 1
            self.events.append((self.sequence, event))
            self.bytes += size
            self.condition.notify_all()

    def subscribe(self, guard, replayed=False):
        cursor = 0
        while True:
            try:
                if guard:guard()
            except InterruptedError:
                if not cursor:raise
                yield {'type':'done', 'finish_reason':'cancelled', 'task_status':'cancelled', 'code':'session_revoked'}
                return
            with self.condition:
                if self.sequence == cursor and not self.done:
                    self.condition.wait(2)
                batch = [(n, e) for n, e in self.events if n > cursor]
                done, error = self.done, self.error
                overflow = bool(batch and batch[0][0] > cursor + 1)
            # Never hold the producer condition during HTTP writes or guards.
            if overflow:
                yield {'type':'reconcile', 'reason':'subscriber_lag'}
                return
            for cursor, event in batch:
                try:
                    if guard:guard()
                except InterruptedError:
                    yield {'type':'done', 'finish_reason':'cancelled', 'task_status':'cancelled', 'code':'session_revoked'}
                    return
                yield {**event, 'replayed':True} if replayed else event
            if done:
                if error:
                    if not cursor:raise error
                    yield {'type':'done', 'finish_reason':'error', 'task_status':'error', 'code':getattr(error, 'code', 'turn_error')}
                return
            if not batch:
                yield {'type':'heartbeat'}


class TurnTransport:
    def __init__(self, sessions):
        self.sessions = sessions
        self.lock = threading.Lock()
        self.channels = OrderedDict()
        self.closed = False

    def stream(self, conversation, message, continuing, web_requested, owner, guard, submission_id, clarification, input_metadata=None):
        repository = self.sessions.owned(owner)
        repository.get(conversation)
        from jarvis.core.input_origin import validate
        input_metadata=validate(input_metadata)
        # Fingerprint includes every proposal field; never reuse another payload.
        payload=[message, continuing, web_requested, clarification]
        if input_metadata is not None:payload.append(input_metadata)
        digest = hashlib.sha256(json.dumps(nfc(payload),
                                         sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        key = (owner, conversation, submission_id or str(uuid4()))
        with self.lock:
            if self.closed:
                raise ModelError('Servicio detenido; recupera el turno guardado.')
            previous = self.channels.get(key)
            if previous and previous[0] != digest:
                raise ValueError('La clave de envío ya identifica otro contenido.')
            if previous and previous[1].done and previous[1].error and not previous[1].events:
                self.channels.pop(key)
                previous = None  # Admission failed: no persisted turn to replay.
            if previous:
                channel = previous[1]
            else:
                if any(not c.done for _, c in self.channels.values()):
                    raise ModelBusy('Jarvis ya tiene una operación activa.')
                channel = TurnChannel()
                self.channels[key] = (digest, channel)
                while len(self.channels) > 16:
                    self.channels.popitem(last=False)
                context = contextvars.copy_context()
                args=(conversation, message, continuing, web_requested, owner, guard, submission_id, clarification)
                if input_metadata is not None:args+= (input_metadata,)
                channel.thread = threading.Thread(target=lambda: context.run(self._produce, channel, *args),
                    name='jarvis-turn', daemon=True)
                channel.thread.start()
        # Closing this iterator releases only the subscriber, never the worker.
        yield from channel.subscribe(guard, replayed=bool(previous))

    def _produce(self, channel, *args):
        terminal = None
        try:
            for event in self.sessions.stream(*args):
                if event.get('type') == 'done':
                    terminal = event
                else:
                    channel.publish(event)
        except (ModelError, ValueError, InterruptedError) as error:
            channel.error = error
        except Exception as error:
            # Exception text can include external content. Log only its type.
            LOGGER.error('turn_worker_failed', extra={'error_type':type(error).__name__})
            channel.error = ModelError('Error interno del turno; recupera su estado guardado.')
        finally:
            with channel.condition:
                # Exhaust the session generator (including cleanup) before publishing
                # its terminal. Subscribers must never see heartbeat after done.
                channel.done = True
                if terminal:
                    if channel.error:
                        LOGGER.error('turn_cleanup_failed', extra={'error_type':type(channel.error).__name__})
                        terminal = {**terminal, 'cleanup_failed': True}
                        if terminal.get('finish_reason') in ('stop', 'length'):
                            terminal = {**terminal, 'original_finish_reason':terminal['finish_reason'],
                                        'finish_reason':'error', 'task_status':'error', 'code':'cleanup_failed'}
                        channel.error = None  # Preserve failures, never publish a second terminal.
                    channel.publish(terminal)
                channel.condition.notify_all()

    def close(self):
        with self.lock:
            self.closed = True
            threads = [c.thread for _, c in self.channels.values() if not c.done]
        active = self.sessions.active
        if active:
            self.sessions.cancel(active['id'], active.get('owner'))
        for thread in threads:
            thread.join(3)
