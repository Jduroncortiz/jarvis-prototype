"""Persistent application state. Connections are short-lived and transactional."""
from contextlib import contextmanager
import json
import math
from pathlib import Path
import sqlite3
import threading


DEFAULTS = {"length_mode": "auto", "manual_tokens": 512, "timeout": 120,
            "temperature": 0.0, "top_p": 1.0, "top_k": 40, "min_p": 0.05,
            "seed": 42, "web_mode": "disabled"}


def validate_options(options, partial=False):
    if not isinstance(options, dict) or set(options) - set(DEFAULTS):
        raise ValueError("Opciones desconocidas.")
    data = {**DEFAULTS, **options}
    if data["length_mode"] not in ("auto", "manual") or data["web_mode"] not in ("disabled", "automatic", "requested"):
        raise ValueError("Modo invalido.")
    for key, low, high in (("manual_tokens", 1, 1536), ("top_k", 1, 100), ("seed", 0, 2**31-1)):
        if type(data[key]) is not int or not low <= data[key] <= high:
            raise ValueError(f"{key} fuera de limites.")
    for key, low, high in (("timeout", 1, 120), ("temperature", 0, 2), ("top_p", 0.01, 1), ("min_p", 0, 1)):
        if type(data[key]) not in (int, float) or not math.isfinite(data[key]) or not low <= data[key] <= high:
            raise ValueError(f"{key} fuera de limites.")
    return options if partial else data


class StateStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "jarvis.sqlite3"
        self.lock = threading.RLock()
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
            db.execute("INSERT OR IGNORE INTO settings VALUES(1, ?)", (json.dumps(DEFAULTS),))

    @contextmanager
    def connect(self):
        with self.lock:
            db = sqlite3.connect(self.path, timeout=5)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()

    def options(self):
        with self.connect() as db:
            return validate_options(json.loads(db.execute("SELECT value FROM settings WHERE id=1").fetchone()[0]))

    def update_options(self, values):
        validate_options(values, partial=True)
        with self.connect() as db:
            current = json.loads(db.execute("SELECT value FROM settings WHERE id=1").fetchone()[0])
            updated = validate_options({**current, **values})
            db.execute("UPDATE settings SET value=? WHERE id=1", (json.dumps(updated),))
        return updated
