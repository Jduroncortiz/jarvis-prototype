"""Conversation persistence is independent of any inference provider."""
import json
import time
from uuid import uuid4
from jarvis.state import validate_options
from jarvis.text import nfc
from jarvis.presentation import presented


class Conversations:
    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS conversations (
                  id TEXT PRIMARY KEY, title TEXT NOT NULL, created REAL NOT NULL, options TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS messages (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
                  role TEXT NOT NULL, content TEXT NOT NULL, status TEXT NOT NULL,
                  request_id TEXT, finish_reason TEXT, usage TEXT);
                CREATE INDEX IF NOT EXISTS messages_conversation ON messages(conversation_id,id);
                CREATE TABLE IF NOT EXISTS summaries (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
                  covered TEXT NOT NULL, content TEXT NOT NULL, digest TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS web_runs (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
                  request_id TEXT NOT NULL, evidence TEXT NOT NULL);
            ''')
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS conversation_tasks (conversation_id TEXT PRIMARY KEY, version INTEGER NOT NULL CHECK(version=1), value TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS turn_submissions (conversation_id TEXT NOT NULL, submission_id TEXT NOT NULL, fingerprint TEXT NOT NULL, request_id TEXT NOT NULL, PRIMARY KEY(conversation_id,submission_id))')
            db.execute("UPDATE messages SET status='interrupted', finish_reason='interrupted' WHERE status='pending'")

    def for_user(self, owner, limit=100):
        return OwnedConversations(self, owner, limit)

    def create(self, title="Nueva conversación", owner=None, limit=100):
        title = nfc(title)
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise ValueError("Título inválido.")
        identifier = str(uuid4())
        with self.store.connect() as db:
            count = db.execute("SELECT COUNT(*) FROM conversations WHERE owner_id=?", (owner,)).fetchone()[0] if owner else db.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
            if count >= limit:
                raise ValueError(f"Límite de {limit} conversaciones; eliminar alguna primero.")
            if owner:
                db.execute("INSERT INTO conversations(id,title,created,options,owner_id) VALUES(?,?,?,?,?)", (identifier, title.strip(), time.time(), "{}", owner))
            else:
                db.execute("INSERT INTO conversations(id,title,created,options) VALUES(?,?,?,?)", (identifier, title.strip(), time.time(), "{}"))
        return self.get(identifier)

    def list(self):
        with self.store.connect() as db:
            return [dict(row) for row in db.execute("SELECT id,title,created FROM conversations ORDER BY created DESC")]

    def get(self, identifier):
        with self.store.connect() as db:
            row = db.execute("SELECT * FROM conversations WHERE id=?", (identifier,)).fetchone()
            if row is None:
                raise ValueError("Conversación no encontrada.")
            result = dict(row)
            result["options"] = json.loads(result["options"])
            result["messages"] = [dict(row) for row in db.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (identifier,))]
            submissions = {r['request_id']: r['submission_id'] for r in db.execute('SELECT request_id,submission_id FROM turn_submissions WHERE conversation_id=?', (identifier,))}
            for message in result['messages']:
                message['submission_id'] = submissions.get(message['request_id'])
                from jarvis.core.conversation_flow import resumable
                message['continuable'] = resumable(message)
                if message['role'] == 'assistant':
                    message['display_content'], message['presentation_label'] = presented(message['content'])
            result["summaries"] = [{**dict(row), "covered": json.loads(row["covered"])} for row in
                                   db.execute("SELECT * FROM summaries WHERE conversation_id=? ORDER BY id", (identifier,))]
            result["web_runs"] = [{"request_id": row["request_id"], "evidence": json.loads(row["evidence"])} for row in
                                  db.execute("SELECT * FROM web_runs WHERE conversation_id=? ORDER BY id", (identifier,))]
            from jarvis.core.resource_provenance import links
            evidence = {r['request_id']:r['evidence'] for r in result['web_runs']}
            for message in result['messages']:
                if message['role']=='assistant':
                    message['resource_links'] = links(message['display_content'], evidence.get(message['request_id'],{}))
            saved = db.execute('SELECT value FROM conversation_tasks WHERE conversation_id=?', (identifier,)).fetchone()
            result['task_context'] = json.loads(saved[0]) if saved else None
            return nfc(result)

    def task_context(self, identifier, value):
        with self.store.connect() as db:
            db.execute('INSERT INTO conversation_tasks VALUES(?,1,?) ON CONFLICT(conversation_id) DO UPDATE SET value=excluded.value',
                       (identifier, json.dumps(nfc(value), ensure_ascii=False)))

    def message(self, identifier, message_id):
        with self.store.connect() as db:
            row = db.execute('SELECT * FROM messages WHERE conversation_id=? AND id=?', (identifier, message_id)).fetchone()
            if not row:
                raise ConversationNotFound('Mensaje no encontrado.')
            evidence = db.execute('SELECT evidence FROM web_runs WHERE conversation_id=? AND request_id=?', (identifier, row['request_id'])).fetchone()
            return {**dict(row), 'response_language':json.loads(evidence[0]).get('response_language', 'es') if evidence else 'es'}

    def submission(self, identifier, key, fingerprint):
        if key is None:
            return None
        from uuid import UUID
        if not isinstance(key, str) or len(key) != 36 or str(UUID(key)) != key:
            raise ValueError('Identificador de envio inválido.')
        with self.store.connect() as db:
            row = db.execute('SELECT * FROM turn_submissions WHERE conversation_id=? AND submission_id=?', (identifier, key)).fetchone()
            if row and row['fingerprint'] != fingerprint:
                raise ValueError('La clave de envio ya identifica otro contenido.')
            return dict(row) if row else None

    def update_options(self, identifier, options):
        validate_options(options, partial=True)
        with self.store.connect() as db:
            row = db.execute("SELECT options FROM conversations WHERE id=?", (identifier,)).fetchone()
            if row is None:
                raise ValueError("Conversación no encontrada.")
            values = {**json.loads(row[0]), **options}
            db.execute("UPDATE conversations SET options=? WHERE id=?", (json.dumps(values), identifier))
        return self.get(identifier)

    def delete(self, identifier):
        with self.store.connect() as db:
            for table in ("messages", "summaries", "web_runs", 'conversation_tasks', 'turn_submissions'):
                db.execute(f"DELETE FROM {table} WHERE conversation_id=?", (identifier,))
            db.execute("DELETE FROM conversations WHERE id=?", (identifier,))

    def reset_options(self, identifier):
        with self.store.connect() as db:
            if db.execute("UPDATE conversations SET options='{}' WHERE id=?", (identifier,)).rowcount != 1:
                raise ValueError("Conversación no encontrada.")
        return self.get(identifier)

    def append(self, identifier, role, content, status="complete", request_id=None):
        content = nfc(content)
        with self.store.connect() as db:
            if db.execute("SELECT id FROM conversations WHERE id=?", (identifier,)).fetchone() is None:
                raise ValueError("Conversación no encontrada.")
            if db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", (identifier,)).fetchone()[0] >= 1000:
                raise ValueError("Límite de historial alcanzado; crear otra conversación.")
            if role == "user":
                db.execute("UPDATE conversations SET title=? WHERE id=? AND title IN ('Nueva conversación','Nueva conversacion')",
                           (" ".join(content.split())[:60] or "Nueva conversación", identifier))
            cursor = db.execute("INSERT INTO messages(conversation_id,role,content,status,request_id) VALUES(?,?,?,?,?)",
                                (identifier, role, content, status, request_id))
            return cursor.lastrowid

    def begin_turn(self, identifier, content, request_id, submission_id=None, fingerprint=None):
        content = nfc(content)
        # Both rows exist before start is acknowledged, or neither is written.
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if self.submission(identifier, submission_id, fingerprint):
                raise ValueError('Envio ya registrado; recuperar el turno existente.')
            if db.execute("SELECT 1 FROM conversations WHERE id=?", (identifier,)).fetchone() is None:
                raise ValueError("Conversación no encontrada.")
            if db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", (identifier,)).fetchone()[0] > 998:
                raise ValueError("Límite de historial alcanzado; crear otra conversación.")
            db.execute("UPDATE conversations SET title=? WHERE id=? AND title IN ('Nueva conversación','Nueva conversacion')",
                       (" ".join(content.split())[:60], identifier))
            user = db.execute("INSERT INTO messages(conversation_id,role,content,status,request_id) VALUES(?,'user',?,'complete',?)",
                              (identifier, content, request_id)).lastrowid
            assistant = db.execute("INSERT INTO messages(conversation_id,role,content,status,request_id) VALUES(?,'assistant','','pending',?)",
                                   (identifier, request_id)).lastrowid
            if submission_id:
                db.execute('INSERT INTO turn_submissions VALUES(?,?,?,?)', (identifier, submission_id, fingerprint, request_id))
            return user, assistant

    def response(self, message_id, text, status, reason=None, usage=None):
        text = nfc(text)
        with self.store.connect() as db:
            db.execute("UPDATE messages SET content=?,status=?,finish_reason=?,usage=? WHERE id=?",
                       (text, status, reason, json.dumps(usage) if usage else None, message_id))

    def summary(self, identifier, covered, text, digest):
        text = nfc(text)
        with self.store.connect() as db:
            row = db.execute("SELECT id FROM summaries WHERE conversation_id=? AND digest=?", (identifier, digest)).fetchone()
            if row:
                return row[0]
            return db.execute("INSERT INTO summaries(conversation_id,covered,content,digest,created) VALUES(?,?,?,?,?)",
                              (identifier, json.dumps(covered), text, digest, time.time())).lastrowid

    def evidence(self, identifier, request_id, result):
        result = nfc(result)
        with self.store.connect() as db:
            old = db.execute('SELECT evidence FROM web_runs WHERE conversation_id=? AND request_id=?', (identifier, request_id)).fetchone()
            if old and json.loads(old[0]).get('transport'):
                result = {**result, 'transport':json.loads(old[0])['transport']}
            updated = db.execute("UPDATE web_runs SET evidence=? WHERE conversation_id=? AND request_id=?",
                                 (json.dumps(result), identifier, request_id)).rowcount
            if not updated:
                db.execute("INSERT INTO web_runs(conversation_id,request_id,evidence) VALUES(?,?,?)",
                           (identifier, request_id, json.dumps(result)))

    def transport_event(self, identifier, submission_id, event):
        import math
        from uuid import UUID
        if not isinstance(submission_id, str) or str(UUID(submission_id)) != submission_id:
            raise ValueError('Identificador de envío inválido.')
        if (not isinstance(event, dict) or set(event) != {'phase','reason','elapsed_ms'} or
                event['phase'] not in ('stream','history','session','reconcile') or
                event['reason'] not in ('client_get_timeout','client_watchdog','explicit_cancel','view_left','background',
                                        'stream_closed','network_error','subscriber_lag','recovered') or
                type(event['elapsed_ms']) not in (int, float) or not math.isfinite(event['elapsed_ms']) or
                not 0 <= event['elapsed_ms'] <= 3600000):
            raise ValueError('Diagnóstico de transporte inválido.')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT request_id FROM turn_submissions WHERE conversation_id=? AND submission_id=?',
                             (identifier, submission_id)).fetchone()
            if not row:
                return False
            saved = db.execute('SELECT evidence FROM web_runs WHERE conversation_id=? AND request_id=?', (identifier, row[0])).fetchone()
            evidence = json.loads(saved[0]) if saved else {}
            evidence['transport'] = (evidence.get('transport', []) + [event])[-16:]
            if saved:
                db.execute('UPDATE web_runs SET evidence=? WHERE conversation_id=? AND request_id=?',
                           (json.dumps(evidence), identifier, row[0]))
            else:
                db.execute('INSERT INTO web_runs(conversation_id,request_id,evidence) VALUES(?,?,?)',
                           (identifier, row[0], json.dumps(evidence)))
        return True


class OwnedConversations:
    """No administrative bypass. Check and operation share the SQLite store lock."""
    def __init__(self, repository, owner, limit):
        if not isinstance(owner, str) or not owner:
            raise ValueError("Propietario requerido.")
        self.repository, self.owner, self.limit = repository, owner, limit

    def create(self, title="Nueva conversación"):
        return self.repository.create(title, self.owner, self.limit)

    def list(self):
        with self.repository.store.connect() as db:
            return [dict(row) for row in db.execute("SELECT id,title,created FROM conversations WHERE owner_id=? ORDER BY created DESC", (self.owner,))]

    def _require(self, db, identifier):
        if db.execute("SELECT 1 FROM conversations WHERE id=? AND owner_id=?", (identifier, self.owner)).fetchone() is None:
            raise ConversationNotFound("Conversación no encontrada.")

    def get(self, identifier):
        return self._call("get", identifier)

    def _call(self, method, identifier, *args, **kwargs):
        with self.repository.store.lock:
            with self.repository.store.connect() as db:
                self._require(db, identifier)
            return getattr(self.repository, method)(identifier, *args, **kwargs)

    def update_options(self, identifier, options):
        return self._call("update_options", identifier, options)

    def delete(self, identifier):
        return self._call("delete", identifier)

    def reset_options(self, identifier):
        return self._call("reset_options", identifier)

    def append(self, identifier, *args, **kwargs):
        return self._call("append", identifier, *args, **kwargs)

    def begin_turn(self, identifier, *args):
        return self._call("begin_turn", identifier, *args)

    def summary(self, identifier, *args):
        return self._call("summary", identifier, *args)

    def evidence(self, identifier, *args):
        return self._call("evidence", identifier, *args)

    def task_context(self, identifier, *args):
        return self._call('task_context', identifier, *args)

    def message(self, identifier, message_id):
        return self._call('message', identifier, message_id)

    def submission(self, identifier, *args):
        return self._call('submission', identifier, *args)

    def transport_event(self, identifier, *args):
        return self._call('transport_event', identifier, *args)

    def response(self, message_id, *args):
        with self.repository.store.lock:
            with self.repository.store.connect() as db:
                row = db.execute("SELECT conversation_id FROM messages WHERE id=?", (message_id,)).fetchone()
                if row is None:
                    raise ConversationNotFound("Conversación no encontrada.")
                self._require(db, row[0])
            return self.repository.response(message_id, *args)


class ConversationNotFound(ValueError):
    pass
