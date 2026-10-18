"""Local identities, migration and opaque sessions. No inference dependencies."""
from collections import OrderedDict
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from uuid import uuid4

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError, InvalidHashError
from jarvis.state import validate_options

VERSION = 1
SESSION_SECONDS = 8 * 60 * 60
IDLE_SECONDS = 30 * 60
LIMITS = {"timeout": 120, "extended_timeout": 300, "output_tokens": 1536, "conversations_per_user": 100}
HASHER = PasswordHasher(time_cost=2, memory_cost=32768, parallelism=1, type=Type.ID)
# A process-wide bound, including admin password changes. Never queue login workers.
HASH_SLOT = threading.Lock()


class AuthError(Exception):
    def __init__(self, message="Sesión requerida.", status=401):
        super().__init__(message)
        self.status = status


def username(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{3,64}", value):
        raise ValueError("Usuario: 3..64 caracteres ASCII, letras, numeros, punto, guion o guion bajo.")
    return value.lower()


def password(value):
    if not isinstance(value, str) or not 12 <= len(value) <= 256:
        raise ValueError("Contraseña requerida: 12..256 caracteres.")
    return value


def digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()


class AuthStore:
    def __init__(self, store, clock=time.time):
        self.store, self.clock = store, clock
        self.attempts, self.attempt_lock = OrderedDict(), threading.Lock()
        self.on_revoke = lambda owner: None
        self.dummy = HASHER.hash(secrets.token_urlsafe(32))

    @property
    def ready(self):
        with self.store.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > VERSION:
                raise RuntimeError("Versión de estado posterior; no se admite downgrade sin restaurar.")
            return version == VERSION

    def bootstrap(self, name, secret, assign_legacy=False):
        """Only invoked by a local interactive operator, never by HTTP."""
        name, secret = username(name), password(secret)
        with HASH_SLOT:
            hashed = HASHER.hash(secret)
        with self.store.lock:
            if self.ready:
                return None  # Repeatable: no replacement of accounts/ownership/passwords.
            with self.store.connect() as db:
                exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='conversations'").fetchone()
                old_count = db.execute("SELECT count(*) FROM conversations").fetchone()[0] if exists else 0
                if old_count and not assign_legacy:
                    raise ValueError("Confirmar explicitamente la asignacion del historial al primer administrador.")
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                backup = self.store.directory / f"before-auth-v1-{stamp}-{secrets.token_hex(4)}.sqlite3"
                fd = os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
                with closing(sqlite3.connect(backup)) as target:
                    db.backup(target)
                # No executescript: it commits implicitly and would break atomic DDL.
                db.execute("BEGIN IMMEDIATE")
                db.execute("CREATE TABLE users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('user','admin')), enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), preferences TEXT NOT NULL)")
                db.execute("CREATE TABLE auth_sessions(token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, csrf TEXT NOT NULL, expires REAL NOT NULL, touched REAL NOT NULL)")
                db.execute("CREATE INDEX auth_session_user ON auth_sessions(user_id)")
                db.execute("CREATE TABLE global_limits(id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
                db.execute("INSERT INTO global_limits VALUES(1,?)", (json.dumps(LIMITS),))
                owner = str(uuid4())
                db.execute("INSERT INTO users VALUES(?,?,?,'admin',1,'{}')", (owner, name, hashed))
                if not exists:
                    db.execute("CREATE TABLE conversations(id TEXT PRIMARY KEY,title TEXT NOT NULL,created REAL NOT NULL,options TEXT NOT NULL)")
                db.execute("ALTER TABLE conversations ADD COLUMN owner_id TEXT NOT NULL DEFAULT ''")
                db.execute("UPDATE conversations SET owner_id=?", (owner,))
                db.execute("CREATE INDEX conversation_owner ON conversations(owner_id,created)")
                db.execute(f"PRAGMA user_version={VERSION}")
            return backup

    def _rate(self, name, address):
        now = self.clock()
        with self.attempt_lock:
            # Bound memory even when attackers rotate names/IPs. Global bucket prevents
            # eviction from turning into unlimited expensive verification attempts.
            for key, maximum in (("global", 60), ("ip:" + address, 20), ("name:" + name, 5)):
                dates = [t for t in self.attempts.get(key, []) if t > now - 300]
                if len(dates) >= maximum:
                    raise AuthError("Demasiados intentos. Esperar cinco minutos.", 429)
                self.attempts[key] = dates + [now]
                self.attempts.move_to_end(key)
            while len(self.attempts) > 2048:
                key = next(k for k in self.attempts if k != "global")
                del self.attempts[key]

    def login(self, name, secret, address):
        # Invalid/unknown/disabled identities have the same message and verification.
        normalized = name.lower() if isinstance(name, str) and len(name) <= 64 else "invalid"
        self._rate(normalized, address)
        if not HASH_SLOT.acquire(blocking=False):
            raise AuthError("Demasiados intentos. Reintentar mas tarde.", 429)
        try:
            with self.store.connect() as db:
                row = db.execute("SELECT * FROM users WHERE username=?", (normalized,)).fetchone()
            candidate = secret if isinstance(secret, str) and len(secret) <= 256 else "invalid"
            try:
                valid = HASHER.verify(row["password_hash"] if row else self.dummy, candidate)
            except (VerificationError, InvalidHashError):
                valid = False
            if not row or not row["enabled"] or not valid:
                raise AuthError("Credenciales no válidas.")
            token, csrf, now = secrets.token_urlsafe(32), secrets.token_urlsafe(32), self.clock()
            with self.store.connect() as db:
                # Password/enable can change while Argon2 runs: never issue a stale session.
                fresh = db.execute("SELECT * FROM users WHERE id=?", (row["id"],)).fetchone()
                if not fresh or not fresh["enabled"] or fresh["password_hash"] != row["password_hash"]:
                    raise AuthError("Credenciales no válidas.")
                db.execute("DELETE FROM auth_sessions WHERE expires<=? OR touched<=?", (now, now-IDLE_SECONDS))
                # Bound persisted sessions per account (oldest evicted, not unlimited).
                db.execute("DELETE FROM auth_sessions WHERE token_hash IN (SELECT token_hash FROM auth_sessions WHERE user_id=? ORDER BY touched DESC LIMIT -1 OFFSET 9)", (row["id"],))
                db.execute("INSERT INTO auth_sessions VALUES(?,?,?,?,?)", (digest(token), row["id"], csrf, now+SESSION_SECONDS, now))
            return token, self.session(token)
        finally:
            HASH_SLOT.release()

    def session(self, token, touch=True):
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise AuthError()
        now = self.clock()
        with self.store.connect() as db:
            row = db.execute("SELECT u.id,u.username,u.role,u.enabled,s.csrf,s.expires,s.touched FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?", (digest(token),)).fetchone()
            if not row or not row["enabled"] or row["expires"] <= now or row["touched"] <= now-IDLE_SECONDS:
                db.execute("DELETE FROM auth_sessions WHERE token_hash=?", (digest(token),))
                raise AuthError()
            if touch:
                db.execute("UPDATE auth_sessions SET touched=? WHERE token_hash=?", (now, digest(token)))
            return {k: row[k] for k in ("id", "username", "role", "csrf", "expires")}

    def logout(self, token):
        with self.store.connect() as db:
            db.execute("DELETE FROM auth_sessions WHERE token_hash=?", (digest(token),))

    def preferences(self, owner):
        with self.store.connect() as db:
            row = db.execute("SELECT preferences FROM users WHERE id=? AND enabled=1", (owner,)).fetchone()
            if row is None:
                raise AuthError()
            return validate_options(json.loads(row[0]), partial=True)

    def languages(self, owner, values=None):
        from jarvis.i18n import language
        self.preferences(owner)
        if values is not None:
            if not isinstance(values, dict) or set(values) != {'ui', 'response'}:
                raise ValueError('Preferencias de idioma inválidas.')
            values = {key: language(value) for key, value in values.items()}
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS language_preferences(owner_id TEXT PRIMARY KEY, version INTEGER NOT NULL CHECK(version=1), value TEXT NOT NULL)')
            if values is not None:
                db.execute('INSERT INTO language_preferences VALUES(?,1,?) ON CONFLICT(owner_id) DO UPDATE SET value=excluded.value',
                           (owner, json.dumps(values)))
            row = db.execute('SELECT value FROM language_preferences WHERE owner_id=?', (owner,)).fetchone()
        return json.loads(row[0]) if row else {'ui': 'es', 'response': 'es'}

    def update_preferences(self, owner, values, reset=False):
        validate_options(values, partial=True)
        with self.store.connect() as db:
            current = self.preferences(owner)
            values = {} if reset else {**current, **values}
            db.execute("UPDATE users SET preferences=? WHERE id=?", (json.dumps(values), owner))
        return values

    def limits(self):
        with self.store.connect() as db:
            return {**LIMITS, **json.loads(db.execute("SELECT value FROM global_limits WHERE id=1").fetchone()[0])}

    def update_limits(self, values):
        if not isinstance(values, dict) or set(values) - set(LIMITS):
            raise ValueError("Límites desconocidos.")
        updated = {**self.limits(), **values}
        for key, maximum in LIMITS.items():
            if type(updated[key]) is not int or not 1 <= updated[key] <= maximum:
                raise ValueError("Límite fuera del presupuesto del despliegue.")
        with self.store.connect() as db:
            db.execute("UPDATE global_limits SET value=? WHERE id=1", (json.dumps(updated),))
        return updated

    def effective(self, owner, conversation=None):
        limits = self.limits()
        data = validate_options({**self.store.options(), **self.preferences(owner), **(conversation or {})})
        data["timeout"] = min(data["timeout"], limits["timeout"])
        data["manual_tokens"] = min(data["manual_tokens"], limits["output_tokens"])
        data['extended_timeout'] = min(data['extended_timeout'], limits['extended_timeout'])
        data['request_timeout'] = data['extended_timeout'] if data['deadline_mode'] == 'extended' else data['timeout']
        return {**data, "output_limit": limits["output_tokens"]}

    def users(self):
        with self.store.connect() as db:
            return [dict(r) for r in db.execute("SELECT id,username,role,enabled FROM users ORDER BY username")]

    def create_user(self, name, secret, role="user", guard=None):
        name, secret = username(name), password(secret)
        if role not in ("user", "admin"):
            raise ValueError("Rol inválido.")
        with HASH_SLOT:
            hashed = HASHER.hash(secret)
        with self.store.connect() as db:
            if guard:
                guard()
            if db.execute("SELECT count(*) FROM users").fetchone()[0] >= 100:
                raise ValueError("Límite de 100 cuentas.")
            try:
                db.execute("INSERT INTO users VALUES(?,?,?,?,1,'{}')", (str(uuid4()), name, hashed, role))
            except sqlite3.IntegrityError as error:
                raise ValueError("Cuenta no disponible.") from error

    def update_user(self, owner, values, guard=None):
        if not isinstance(values, dict) or set(values) - {"role", "enabled", "password"}:
            raise ValueError("Cambio de cuenta inválido; no se admite eliminar cuentas.")
        hashed = None
        if "password" in values:
            with HASH_SLOT:
                hashed = HASHER.hash(password(values["password"]))
        with self.store.connect() as db:
            if guard:
                guard()
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM users WHERE id=?", (owner,)).fetchone()
            if not row:
                raise ValueError("Cuenta no encontrada.")
            role, enabled = values.get("role", row["role"]), values.get("enabled", bool(row["enabled"]))
            if role not in ("admin", "user") or type(enabled) is not bool:
                raise ValueError("Rol o activación inválida.")
            if row["role"] == "admin" and row["enabled"] and (role != "admin" or not enabled):
                if db.execute("SELECT count(*) FROM users WHERE role='admin' AND enabled=1").fetchone()[0] <= 1:
                    raise ValueError("No se puede deshabilitar ni degradar al último administrador.")
            db.execute("UPDATE users SET role=?,enabled=?,password_hash=? WHERE id=?", (role, int(enabled), hashed or row["password_hash"], owner))
            # Also revoke on role change so no stale authorization remains in-flight.
            db.execute("DELETE FROM auth_sessions WHERE user_id=?", (owner,))
        self.on_revoke(owner)

    def change_password(self, owner, old, new, guard=None):
        password(new)
        with HASH_SLOT:
            with self.store.connect() as db:
                row = db.execute("SELECT password_hash FROM users WHERE id=? AND enabled=1", (owner,)).fetchone()
            try:
                valid = row and isinstance(old, str) and len(old) <= 256 and HASHER.verify(row[0], old)
            except VerificationError:
                valid = False
            if not valid:
                raise AuthError("Credenciales no válidas.")
            hashed = HASHER.hash(new)
            with self.store.connect() as db:
                if guard:
                    guard()
                if db.execute("UPDATE users SET password_hash=? WHERE id=? AND enabled=1 AND password_hash=?", (hashed, owner, row[0])).rowcount != 1:
                    raise AuthError()
                db.execute("DELETE FROM auth_sessions WHERE user_id=?", (owner,))
        self.on_revoke(owner)
