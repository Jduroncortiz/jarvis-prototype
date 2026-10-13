"""Single-model activation owned by the unprivileged runtime supervisor."""
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import threading
import time
from uuid import uuid4

from jarvis.models.profiles import PROFILE_PATH, load_profile, verify_artifact


def profiles():
    return [load_profile(p["id"]) for p in json.loads(PROFILE_PATH.read_text())["profiles"]]


def saved_profile(directory, fallback):
    path = Path(directory) / "active-profile.json"
    return load_profile(json.loads(path.read_text())["profile"]).id if path.exists() else fallback


def ready_profile(port, profile):
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        if response.status != 200:
            return False
        response.read(4096)
        connection.request("GET", "/props")
        response = connection.getresponse()
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            return False
        import hashlib
        data = json.loads(raw)
        template = data.get("chat_template")
        return (isinstance(template, str) and hashlib.sha256(template.encode()).hexdigest() == profile.template_sha256
                and data.get("default_generation_settings", {}).get("n_ctx") == profile.context_tokens
                and (data.get("model_alias") == profile.alias or profile.alias in data.get("model_aliases", [])))
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, HTTPException):
        return False
    finally:
        connection.close()


class ModelControl:
    def __init__(self, server, child_factory, directory, models, memory_mib, activation_timeout=120):
        self.server, self.factory = server, child_factory
        self.directory, self.models = Path(directory), Path(models)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.memory_mib, self.timeout = memory_mib, activation_timeout
        self.lock = threading.Lock()
        self.operation = None
        self.worker = None
        self.shutdown = threading.Event()

    def status(self):
        with self.lock:
            operation = dict(self.operation) if self.operation else None
        available = []
        for profile in profiles():
            path = self.models / profile.model_file
            # Full checksum occurs before activation; listing is deliberately cheap.
            try:
                size = path.stat().st_size
            except OSError:
                size = None
            available.append({"profile": profile.summary(), "present": size is not None,
                              "size_matches": size == profile.model_bytes,
                              "within_memory_budget": profile.deployment_memory_mib <= self.memory_mib})
        return {"active": self.server.profile.id, "operation": operation,
                "profiles": available, "runtime": self.server.child.snapshot(),
                "deployment": {"memory_mib": self.memory_mib, "restart_required": ["threads", "memory", "context"]}}

    def activate(self, profile_id):
        profile = load_profile(profile_id)
        if profile.deployment_memory_mib > self.memory_mib:
            raise ValueError("Perfil supera el limite de memoria del despliegue; requiere reinicio del operador.")
        if not self.server.generation_lock.acquire(blocking=False):
            raise BlockingIOError("Runtime ocupado; terminar o cancelar la peticion antes de activar.")
        with self.lock:
            self.operation = {"id": str(uuid4()), "stage": "verifying", "target": profile.id, "error": None}
        self.worker = threading.Thread(target=self._activate, args=(profile,), daemon=True)
        self.worker.start()
        return self.status()["operation"]

    def _stage(self, stage, error=None):
        with self.lock:
            self.operation.update(stage=stage, error=error)

    def _wait(self, profile):
        deadline = time.monotonic() + self.timeout
        while not self.shutdown.is_set() and time.monotonic() < deadline:
            if ready_profile(self.server.upstream_port, profile):
                return
            if self.server.child.snapshot().get("state") in ("exhausted", "unavailable"):
                raise RuntimeError("runtime_unavailable")
            time.sleep(.2)
        raise TimeoutError("activation_timeout")

    def _replace(self, profile):
        self.server.child.stop()
        if self.shutdown.is_set():
            raise RuntimeError("shutdown")
        if getattr(self.server.child, "process", None) is not None:
            raise RuntimeError("previous_child_still_running")
        self.server.child = self.factory(profile)
        if self.shutdown.is_set():
            self.server.child.stop()
            raise RuntimeError("shutdown")
        self.server.profile = profile
        if not self.server.child.start():
            raise RuntimeError("verified_launch_failed")
        self.server.child.start_monitor()
        self._wait(profile)

    def _save(self, profile):
        target = self.directory / "active-profile.json"
        temp = self.directory / ("active-" + uuid4().hex + ".tmp")
        try:
            with temp.open("x", encoding="utf-8") as output:
                json.dump({"profile": profile.id}, output)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)

    def _activate(self, profile):
        previous = self.server.profile
        changed = False
        try:
            verify_artifact(self.models / profile.model_file, profile.model_bytes, profile.model_sha256)
            if self.shutdown.is_set():
                return
            self._stage("loading")
            changed = True
            self._replace(profile)
            self._save(profile)
            self._stage("ready")
        except (OSError, ValueError, RuntimeError) as error:
            # Only fixed categories, never child output or user data.
            failure = "activation_timeout" if isinstance(error, TimeoutError) else "activation_failed"
            if changed and not self.shutdown.is_set():
                self._stage("rolling_back", failure)
                try:
                    self._replace(previous)  # _launch re-verifies the previous GGUF too.
                    self._stage("rolled_back", failure)
                except (OSError, ValueError, RuntimeError):
                    self.server.child.stop()
                    self._stage("unavailable", "rollback_failed")
            else:
                self._stage("rejected", "artifact_invalid")
        finally:
            self.server.generation_lock.release()

    def close(self):
        self.shutdown.set()
        if self.worker:
            self.worker.join(timeout=5)
