from contextlib import closing
from http.client import HTTPConnection
import json
import io
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from argon2 import extract_parameters, Type
from jarvis.auth import AuthStore, AuthError, HASH_SLOT, SESSION_SECONDS, IDLE_SECONDS
from jarvis.bootstrap import main as bootstrap_main
from jarvis.config import Settings
from jarvis.conversations import Conversations, ConversationNotFound
from jarvis.core.sessions import Sessions
from jarvis.interfaces.http import make_server
from jarvis.models.base import ModelDelta
from jarvis.state import StateStore
from auth_helpers import PASSWORD, bootstrap, headers


class MultiuserTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        auth = bootstrap(self.directory.name)
        auth.create_user("alice", PASSWORD)
        auth.create_user("bob", PASSWORD)
        self.server = make_server(Settings("127.0.0.1", 0, "fake-test", "test", "ERROR", state_dir=self.directory.name))
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.stop)
        self.admin, self.alice, self.bob = (headers(self.server, name) for name in ("admin", "alice", "bob"))
        self.users = {row["username"]: row["id"] for row in self.server.auth.users()}

    def stop(self):
        self.server.shutdown()
        self.thread.join(3)
        self.server.server_close()
        self.assertFalse(self.thread.is_alive())

    def call(self, path, body=None, actor=None, extra=None, headers_only=False):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        h = dict(actor or {"Host": "jarvis.home", "Origin": "http://jarvis.home", "Content-Type": "application/json"})
        h.update(extra or {})
        encoded = None if body is None else json.dumps(body)
        if headers_only:
            h["Content-Length"] = str(len(encoded.encode()))
        try:
            conn.request("GET" if body is None else "POST", path, None if headers_only else encoded, h)
            response = conn.getresponse()
            raw = response.read()
            payload = [json.loads(line[6:]) for line in raw.splitlines() if line.startswith(b"data: ")] if response.getheader("Content-Type", "").startswith("text/event-stream") else json.loads(raw)
            return response.status, payload, dict(response.getheaders())
        finally:
            conn.close()

    def conversation(self, actor):
        status, data, _ = self.call("/api/conversations", {}, actor)
        self.assertEqual(status, 201)
        return data["id"]

    def test_two_users_api_isolation_including_administrator(self):
        a, b = self.conversation(self.alice), self.conversation(self.bob)
        for identifier, actor, text in ((a, self.alice, "Dato privado A"), (b, self.bob, "Dato privado B")):
            status, events, _ = self.call(f"/api/conversations/{identifier}/stream", {"message": text}, actor)
            self.assertEqual(status, 200)
            self.assertEqual(events[-1]["finish_reason"], "stop")
        self.assertEqual([r["id"] for r in self.call("/api/conversations", actor=self.alice)[1]["conversations"]], [a])
        self.assertEqual(self.call("/api/conversations", actor=self.admin)[1]["conversations"], [])
        for actor, target in ((self.bob, a), (self.admin, a), (self.alice, b)):
            for suffix, body in (("", None), ("/options", {"timeout": 1}), ("/reset-options", {}),
                                 ("/delete", {}), ("/stream", {"message": "Robar contexto"}), ("/stream", {"continue": True})):
                with self.subTest(suffix=suffix):
                    self.assertEqual(self.call(f"/api/conversations/{target}{suffix}", body, actor)[0], 404)
        self.assertIn("Dato privado A", str(self.call(f"/api/conversations/{a}", actor=self.alice)[1]))
        self.assertNotIn("Dato privado B", str(self.call(f"/api/conversations/{a}", actor=self.alice)[1]))

    def test_preferences_precedence_limits_and_provider_capabilities(self):
        a = self.conversation(self.alice)
        self.call("/api/settings", {"temperature": .2, "manual_tokens": 700}, self.admin)
        self.call("/api/preferences", {"temperature": .4, "length_mode": "manual", "manual_tokens": 600}, self.alice)
        self.call("/api/preferences", {"temperature": .8}, self.bob)
        self.call(f"/api/conversations/{a}/options", {"temperature": .6, "manual_tokens": 500}, self.alice)
        self.assertEqual(self.call(f"/api/conversations/{a}", actor=self.alice)[1]["effective_options"]["temperature"], .6)
        self.assertEqual(self.call("/api/preferences", actor=self.bob)[1]["effective_options"]["temperature"], .8)
        self.call("/api/limits", {"output_tokens": 16, "timeout": 2}, self.admin)
        effective = self.call(f"/api/conversations/{a}", actor=self.alice)[1]["effective_options"]
        self.assertEqual(effective["manual_tokens"], 16)
        self.assertEqual(effective["timeout"], 2)
        self.call(f"/api/conversations/{a}/reset-options", {}, self.alice)
        self.assertEqual(self.call(f"/api/conversations/{a}", actor=self.alice)[1]["effective_options"]["temperature"], .4)
        self.call("/api/preferences/reset", {}, self.alice)
        self.assertEqual(self.call("/api/preferences", actor=self.alice)[1]["effective_options"]["temperature"], .2)
        for path, body in (("/api/preferences", {"timeout": 121}), ("/api/limits", {"output_tokens": 2000})):
            self.assertEqual(self.call(path, body, self.admin)[0], 400)

    def test_user_cannot_administer_or_activate_and_key_is_not_login(self):
        for path, body in (("/api/admin/users", {"username": "carol", "password": PASSWORD}),
                           ("/api/admin/users/"+self.users["bob"], {"enabled": False}),
                           ("/api/models/activate", {"profile": "arbitrary"}),
                           ("/api/settings", {"timeout": 1}), ("/api/limits", {"timeout": 1})):
            self.assertEqual(self.call(path, body, self.alice)[0], 403)
        self.assertEqual(self.call("/api/admin/users", actor=self.alice)[0], 403)
        for path, body in (("/api/chat", {"message": "Hola"}), ("/api/conversations", None), ("/api/settings", None)):
            self.assertEqual(self.call(path, body, extra={"X-Jarvis-Key": "a"*48})[0], 401)

    def test_logs_do_not_contain_credentials_session_or_history(self):
        private_text = "PRIVATE-HISTORY-DO-NOT-LOG"
        with self.assertLogs("jarvis", level="INFO") as captured:
            self.assertEqual(self.call("/api/chat", {"message": private_text}, self.alice)[0], 200)
            self.assertEqual(self.call("/api/login", {"username": "bob", "password": PASSWORD})[0], 200)
        logs = str([record.__dict__ for record in captured.records])
        for value in (private_text, PASSWORD, self.alice["Cookie"], self.alice["X-CSRF-Token"]):
            self.assertNotIn(value, logs)

    def test_login_cookie_logout_csrf_origin_and_host(self):
        status, actor, h = self.call("/api/login", {"username": "alice", "password": PASSWORD})
        self.assertEqual(status, 200)
        cookie = h["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertNotIn("Secure", cookie)
        for extra in ({"Origin": "http://evil.test"}, {"Origin": ""}, {"Host": "evil.test"},
                      {"X-CSRF-Token": "wrong"}, {"Content-Type": "text/plain"}):
            # Header rejection precedes body reads. Sending an unread body while
            # the server closes creates a TCP reset race on Windows, not an
            # authentication result. Keep the advertised length, send no body.
            self.assertEqual(self.call("/api/preferences", {"timeout": 1}, self.alice, extra, headers_only=True)[0], 403)
        self.assertEqual(self.call("/api/logout", {}, self.alice)[0], 200)
        self.assertEqual(self.call("/api/session", actor=self.alice)[0], 401)
        self.assertEqual(self.call("/api/session", actor=self.bob)[0], 200)
        self.server.public_origin = "https://jarvis.home"
        status, _, h = self.call("/api/login", {"username": "bob", "password": PASSWORD}, extra={"Origin": "https://jarvis.home"})
        self.assertEqual(status, 200)
        self.assertIn("; Secure", h["Set-Cookie"])

    def test_password_change_reset_disable_and_role_revocation(self):
        other_alice = headers(self.server, "alice")
        changed = PASSWORD + "-new"
        self.assertEqual(self.call("/api/password", {"old_password": PASSWORD, "password": changed}, self.alice)[0], 200)
        for actor in (self.alice, other_alice):
            self.assertEqual(self.call("/api/session", actor=actor)[0], 401)
        self.assertEqual(self.call("/api/login", {"username": "alice", "password": PASSWORD})[0], 401)
        self.alice = headers(self.server, "alice", changed)
        self.assertEqual(self.call("/api/admin/users/"+self.users["alice"], {"password": PASSWORD}, self.admin)[0], 200)
        self.assertEqual(self.call("/api/session", actor=self.alice)[0], 401)
        self.assertEqual(self.call("/api/admin/users/"+self.users["bob"], {"enabled": False}, self.admin)[0], 200)
        self.assertEqual(self.call("/api/session", actor=self.bob)[0], 401)
        self.assertEqual(self.call("/api/login", {"username": "bob", "password": PASSWORD})[0], 401)
        self.assertEqual(self.call("/api/admin/users/"+self.users["alice"], {"role": "admin"}, self.admin)[0], 200)
        self.assertEqual(self.call("/api/admin/users/"+self.users["alice"], {"role": "user"}, self.admin)[0], 200)

    def test_last_admin_and_creation_no_inherited_history(self):
        for body in ({"enabled": False}, {"role": "user"}, {"delete": True}):
            self.assertEqual(self.call("/api/admin/users/"+self.users["admin"], body, self.admin)[0], 400)
        self.conversation(self.admin)
        self.assertEqual(self.call("/api/admin/users", {"username": "carol", "password": PASSWORD}, self.admin)[0], 201)
        carol = headers(self.server, "carol")
        self.assertEqual(self.call("/api/conversations", actor=carol)[1]["conversations"], [])

    def test_login_limits_non_enumeration_and_cost_slot(self):
        self.server.auth.attempts.clear()
        for name in ("alice", "not-existing"):
            for n in range(5):
                status, data, _ = self.call("/api/login", {"username": name, "password": "wrong"})
                self.assertEqual((status, data["error"]), (401, "Credenciales no válidas."))
            self.assertEqual(self.call("/api/login", {"username": name, "password": "wrong"})[0], 429)
        with HASH_SLOT:
            self.assertEqual(self.call("/api/login", {"username": "bob", "password": PASSWORD})[0], 429)

    def test_session_expiry_idle_and_hash_storage(self):
        auth = self.server.auth
        token = self.alice["Cookie"].split("=", 1)[1]
        with self.server.store.connect() as db:
            row = db.execute("SELECT password_hash FROM users WHERE id=?", (self.users["alice"],)).fetchone()
            parameters = extract_parameters(row[0])
            self.assertEqual(parameters.type, Type.ID)
            self.assertEqual((parameters.memory_cost, parameters.time_cost, parameters.parallelism), (32768, 2, 1))
            self.assertNotIn(token, str([dict(r) for r in db.execute("SELECT * FROM auth_sessions")]))
            self.assertNotIn(PASSWORD, row[0])
        now = auth.clock()
        auth.clock = lambda: now + IDLE_SECONDS + 1
        self.assertEqual(self.call("/api/session", actor=self.alice)[0], 401)
        auth.clock = lambda: now
        fresh = headers(self.server, "alice")
        auth.clock = lambda: now + SESSION_SECONDS + 1
        self.assertEqual(self.call("/api/session", actor=fresh)[0], 401)

    def test_api_concurrent_stream_cancel_ownership_and_revocation(self):
        identifier = self.conversation(self.alice)
        entered, release = threading.Event(), threading.Event()
        def stream(request):
            entered.set()
            yield ModelDelta("Primero")
            release.wait(3)
            yield ModelDelta("No divulgar tras revocacion")
            yield ModelDelta(finish_reason="stop", prompt_tokens=3, completion_tokens=4)
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=4)
        self.addCleanup(conn.close)
        with patch.object(self.server.coordinator.provider, "stream", stream), patch.object(self.server.coordinator.provider, "cancel"):
            conn.request("POST", f"/api/conversations/{identifier}/stream", json.dumps({"message": "Hola"}), self.alice)
            response = conn.getresponse()
            first = json.loads(response.readline()[6:])
            self.assertEqual(first["type"], "start")
            self.assertTrue(entered.wait(2))
            request_id = first["request_id"]
            for actor in (self.bob, self.admin):
                self.assertFalse(self.call("/api/cancel", {"request_id": request_id}, actor)[1]["cancelled"])
            self.assertFalse(self.server.sessions.active["cancel"].is_set())
            self.assertEqual(self.call("/api/admin/users/"+self.users["alice"], {"enabled": False}, self.admin)[0], 200)
            self.assertTrue(self.server.sessions.active["cancel"].is_set())
            release.set()
            remainder = response.read()
            self.assertNotIn(b"No divulgar", remainder)
            self.assertIn(b"cancelled", remainder)
        self.assertFalse(self.server.sessions.slot.locked())
        self.assertEqual(self.call("/api/chat", {"message": "Hola"}, self.bob)[0], 200)

    def test_owned_cancel_then_second_request(self):
        owner = self.users["alice"]
        identifier = self.conversation(self.alice)
        generator = self.server.sessions.stream(identifier, "Hola", owner=owner)
        first = next(generator)
        with patch.object(self.server.coordinator.provider, "cancel") as cancel:
            self.assertTrue(self.call("/api/cancel", {"request_id": first["request_id"]}, self.alice)[1]["cancelled"])
            self.assertEqual(list(generator)[-1]["finish_reason"], "cancelled")
            cancel.assert_called_once_with(first["request_id"])
        self.assertEqual(self.call("/api/chat", {"message": "Hola"}, self.bob)[0], 200)

    def test_model_activation_serialized_preserves_all_state_and_restart(self):
        identifier = self.conversation(self.alice)
        self.call("/api/preferences", {"temperature": .7}, self.alice)
        self.call(f"/api/conversations/{identifier}/stream", {"message": "Persistir"}, self.alice)
        before = self.call(f"/api/conversations/{identifier}", actor=self.alice)[1]
        provider = self.server.coordinator.provider
        with patch.object(provider, "activate", return_value={"stage": "loading"}, create=True) as activate:
            self.assertEqual(self.call("/api/models/activate", {"profile": "registered"}, self.alice)[0], 403)
            self.server.sessions.slot.acquire()
            try:
                self.assertEqual(self.call("/api/models/activate", {"profile": "registered"}, self.admin)[0], 429)
                activate.assert_not_called()
            finally:
                self.server.sessions.slot.release()
            self.assertEqual(self.call("/api/models/activate", {"profile": "registered"}, self.admin)[0], 202)
            activate.assert_called_once_with("registered")
        self.assertEqual(self.call(f"/api/conversations/{identifier}", actor=self.alice)[1], before)
        restarted = make_server(Settings("127.0.0.1", 0, "fake-test", "test", "ERROR", state_dir=self.directory.name))
        try:
            token = self.alice["Cookie"].split("=", 1)[1]
            self.assertEqual(restarted.auth.session(token)["id"], self.users["alice"])
            self.assertEqual(restarted.auth.preferences(self.users["alice"])["temperature"], .7)
            self.assertEqual(restarted.sessions.owned(self.users["alice"]).get(identifier)["messages"], before["messages"])
            self.assertEqual(len(restarted.auth.users()), 3)
        finally:
            restarted.server_close()


class MigrationTest(unittest.TestCase):
    def test_bootstrap_cli_requires_terminal_no_password_fallback(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch("sys.argv", ["bootstrap", "--state-dir", directory]), \
             patch("jarvis.bootstrap.sys.stdin.isatty", return_value=False), \
             patch("jarvis.bootstrap.getpass.getpass") as prompt:
            with self.assertRaisesRegex(SystemExit, "Terminal interactiva"):
                bootstrap_main()
            prompt.assert_not_called()
            self.assertFalse(AuthStore(StateStore(directory)).ready)

    def test_bootstrap_cli_interactive_and_repeatable(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch("sys.argv", ["bootstrap", "--state-dir", directory]), \
             patch("jarvis.bootstrap.sys.stdin.isatty", return_value=True), \
             patch("jarvis.bootstrap.sys.stderr.isatty", return_value=True), \
             patch("builtins.input", side_effect=["operator", "ASIGNAR"]), \
             patch("jarvis.bootstrap.getpass.getpass", side_effect=[PASSWORD, PASSWORD]) as prompt, \
             patch("sys.stdout", new_callable=io.StringIO) as output:
            bootstrap_main()
            auth = AuthStore(StateStore(directory))
            self.assertTrue(auth.ready)
            self.assertEqual(auth.users()[0]["username"], "operator")
            self.assertEqual(prompt.call_count, 2)
            bootstrap_main()
            self.assertEqual(prompt.call_count, 2)
            self.assertNotIn(PASSWORD, output.getvalue())

    def test_explicit_transactional_repeatable_migration_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            store = StateStore(directory)
            repo = Conversations(store)
            identifier = repo.create()["id"]
            repo.append(identifier, "user", "Mensaje original")
            repo.summary(identifier, [1], "Resumen original", "digest")
            repo.evidence(identifier, "request", {"read": [{"url": "https://example.org/", "text": "Fuente"}]})
            store.update_options({"temperature": .3})
            original = repo.get(identifier)
            auth = AuthStore(store)
            with self.assertRaises(ValueError):
                auth.bootstrap("admin", PASSWORD)
            self.assertFalse(auth.ready)
            self.assertEqual(list(Path(directory).glob("before-auth*")), [])
            backup = auth.bootstrap("admin", PASSWORD, assign_legacy=True)
            owner = auth.users()[0]["id"]
            migrated = repo.for_user(owner).get(identifier)
            for key in ("messages", "summaries", "web_runs", "options"):
                self.assertEqual(migrated[key], original[key])
            self.assertEqual(store.options()["temperature"], .3)
            self.assertIsNone(auth.bootstrap("another", PASSWORD, assign_legacy=True))
            self.assertEqual(len(auth.users()), 1)
            auth.create_user("alice", PASSWORD)
            alice = next(r["id"] for r in auth.users() if r["username"] == "alice")
            self.assertEqual(repo.for_user(alice).list(), [])
            with self.assertRaises(ConversationNotFound):
                repo.for_user(alice).get(identifier)
            shutil.copyfile(backup, store.path)  # No open application connections.
            restored = StateStore(directory)
            self.assertFalse(AuthStore(restored).ready)
            self.assertEqual(Conversations(restored).get(identifier), original)
            self.assertEqual(restored.options()["temperature"], .3)

    def test_ddl_failure_rolls_back_schema_ownership_and_version(self):
        with tempfile.TemporaryDirectory() as directory:
            store = StateStore(directory)
            Conversations(store).create()
            with store.connect() as db:
                db.execute("CREATE INDEX conversation_owner ON settings(id)")
            auth = AuthStore(store)
            with self.assertRaises(sqlite3.OperationalError):
                auth.bootstrap("admin", PASSWORD, assign_legacy=True)
            with store.connect() as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
                self.assertNotIn("owner_id", [r[1] for r in db.execute("PRAGMA table_info(conversations)")])
                self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='users'").fetchone())
            backup = next(Path(directory).glob("before-auth*"))
            with closing(sqlite3.connect(backup)) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_unmigrated_http_is_unavailable_without_mutating_history(self):
        with tempfile.TemporaryDirectory() as directory:
            store = StateStore(directory)
            repo = Conversations(store)
            identifier = repo.create()["id"]
            repo.append(identifier, "assistant", "Parcial", "pending")
            server = make_server(Settings("127.0.0.1", 0, "fake-test", "test", "ERROR", state_dir=directory))
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                conn.request("POST", "/api/login", '{"username":"admin","password":"unused"}', {"Host": "jarvis.home", "Origin": "http://jarvis.home", "Content-Type": "application/json"})
                response = conn.getresponse()
                self.assertEqual(response.status, 503)
                response.read()
                conn.close()
                self.assertEqual(repo.get(identifier)["messages"][0]["status"], "pending")
            finally:
                server.shutdown()
                thread.join(3)
                server.server_close()
