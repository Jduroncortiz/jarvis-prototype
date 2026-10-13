"""Synthetic accounts only; no production default password."""
from urllib.parse import urlsplit
from jarvis.auth import AuthStore
from jarvis.state import StateStore

PASSWORD = "synthetic-test-password-2026"


def bootstrap(directory):
    auth = AuthStore(StateStore(directory))
    auth.bootstrap("admin", PASSWORD, assign_legacy=True)
    return auth


def headers(server, name="admin", secret=PASSWORD):
    token, actor = server.auth.login(name, secret, "test-fixture")
    return {"Host": urlsplit(server.public_origin).netloc, "Origin": server.public_origin,
            "Content-Type": "application/json", "Cookie": "jarvis_session=" + token,
            "X-CSRF-Token": actor["csrf"]}
