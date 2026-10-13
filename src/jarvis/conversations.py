"""Conversation persistence is independent of any inference provider."""
import json
import time
from uuid import uuid4
from jarvis.state import validate_options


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
            db.execute("UPDATE messages SET status='interrupted', finish_reason='interrupted' WHERE status='pending'")

    def for_user(self, owner, limit=100):
        return OwnedConversations(self, owner, limit)

    def create(self, title="Nueva conversacion", owner=None, limit=100):
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise ValueError("Titulo invalido.")
        identifier = str(uuid4())
        with self.store.connect() as db:
            count = db.execute("SELECT COUNT(*) FROM conversations WHERE owner_id=?", (owner,)).fetchone()[0] if owner else db.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
            if count >= limit:
                raise ValueError(f"Limite de {limit} conversaciones; eliminar alguna primero.")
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
                raise ValueError("Conversacion no encontrada.")
            result = dict(row)
            result["options"] = json.loads(result["options"])
            result["messages"] = [dict(row) for row in db.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (identifier,))]
            result["summaries"] = [{**dict(row), "covered": json.loads(row["covered"])} for row in
                                   db.execute("SELECT * FROM summaries WHERE conversation_id=? ORDER BY id", (identifier,))]
            result["web_runs"] = [{"request_id": row["request_id"], "evidence": json.loads(row["evidence"])} for row in
                                  db.execute("SELECT * FROM web_runs WHERE conversation_id=? ORDER BY id", (identifier,))]
            return result

    def update_options(self, identifier, options):
        validate_options(options, partial=True)
        with self.store.connect() as db:
            row = db.execute("SELECT options FROM conversations WHERE id=?", (identifier,)).fetchone()
            if row is None:
                raise ValueError("Conversacion no encontrada.")
            values = {**json.loads(row[0]), **options}
            db.execute("UPDATE conversations SET options=? WHERE id=?", (json.dumps(values), identifier))
        return self.get(identifier)

    def delete(self, identifier):
        with self.store.connect() as db:
            for table in ("messages", "summaries", "web_runs"):
                db.execute(f"DELETE FROM {table} WHERE conversation_id=?", (identifier,))
            db.execute("DELETE FROM conversations WHERE id=?", (identifier,))

    def reset_options(self, identifier):
        with self.store.connect() as db:
            if db.execute("UPDATE conversations SET options='{}' WHERE id=?", (identifier,)).rowcount != 1:
                raise ValueError("Conversacion no encontrada.")
        return self.get(identifier)

    def append(self, identifier, role, content, status="complete", request_id=None):
        with self.store.connect() as db:
            if db.execute("SELECT id FROM conversations WHERE id=?", (identifier,)).fetchone() is None:
                raise ValueError("Conversacion no encontrada.")
            if db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", (identifier,)).fetchone()[0] >= 1000:
                raise ValueError("Limite de historial alcanzado; crear otra conversacion.")
            if role == "user":
                db.execute("UPDATE conversations SET title=? WHERE id=? AND title='Nueva conversacion'",
                           (" ".join(content.split())[:60] or "Nueva conversacion", identifier))
            cursor = db.execute("INSERT INTO messages(conversation_id,role,content,status,request_id) VALUES(?,?,?,?,?)",
                                (identifier, role, content, status, request_id))
            return cursor.lastrowid

    def begin_turn(self, identifier, content, request_id):
        # Both rows exist before start is acknowledged, or neither is written.
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM conversations WHERE id=?", (identifier,)).fetchone() is None:
                raise ValueError("Conversacion no encontrada.")
            if db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", (identifier,)).fetchone()[0] > 998:
                raise ValueError("Limite de historial alcanzado; crear otra conversacion.")
            db.execute("UPDATE conversations SET title=? WHERE id=? AND title='Nueva conversacion'",
                       (" ".join(content.split())[:60], identifier))
            user = db.execute("INSERT INTO messages(conversation_id,role,content,status,request_id) VALUES(?,'user',?,'complete',?)",
                              (identifier, content, request_id)).lastrowid
            assistant = db.execute("INSERT INTO messages(conversation_id,role,content,status,request_id) VALUES(?,'assistant','','pending',?)",
                                   (identifier, request_id)).lastrowid
            return user, assistant

    def response(self, message_id, text, status, reason=None, usage=None):
        with self.store.connect() as db:
            db.execute("UPDATE messages SET content=?,status=?,finish_reason=?,usage=? WHERE id=?",
                       (text, status, reason, json.dumps(usage) if usage else None, message_id))

    def summary(self, identifier, covered, text, digest):
        with self.store.connect() as db:
            row = db.execute("SELECT id FROM summaries WHERE conversation_id=? AND digest=?", (identifier, digest)).fetchone()
            if row:
                return row[0]
            return db.execute("INSERT INTO summaries(conversation_id,covered,content,digest,created) VALUES(?,?,?,?,?)",
                              (identifier, json.dumps(covered), text, digest, time.time())).lastrowid

    def evidence(self, identifier, request_id, result):
        with self.store.connect() as db:
            updated = db.execute("UPDATE web_runs SET evidence=? WHERE conversation_id=? AND request_id=?",
                                 (json.dumps(result), identifier, request_id)).rowcount
            if not updated:
                db.execute("INSERT INTO web_runs(conversation_id,request_id,evidence) VALUES(?,?,?)",
                           (identifier, request_id, json.dumps(result)))


class OwnedConversations:
    """No administrative bypass. Check and operation share the SQLite store lock."""
    def __init__(self, repository, owner, limit):
        if not isinstance(owner, str) or not owner:
            raise ValueError("Propietario requerido.")
        self.repository, self.owner, self.limit = repository, owner, limit

    def create(self, title="Nueva conversacion"):
        return self.repository.create(title, self.owner, self.limit)

    def list(self):
        with self.repository.store.connect() as db:
            return [dict(row) for row in db.execute("SELECT id,title,created FROM conversations WHERE owner_id=? ORDER BY created DESC", (self.owner,))]

    def _require(self, db, identifier):
        if db.execute("SELECT 1 FROM conversations WHERE id=? AND owner_id=?", (identifier, self.owner)).fetchone() is None:
            raise ConversationNotFound("Conversacion no encontrada.")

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

    def response(self, message_id, *args):
        with self.repository.store.lock:
            with self.repository.store.connect() as db:
                row = db.execute("SELECT conversation_id FROM messages WHERE id=?", (message_id,)).fetchone()
                if row is None:
                    raise ConversationNotFound("Conversacion no encontrada.")
                self._require(db, row[0])
            return self.repository.response(message_id, *args)


class ConversationNotFound(ValueError):
    pass
