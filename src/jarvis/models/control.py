"""Single-model activation owned by the unprivileged runtime supervisor."""
from http.client import HTTPConnection, HTTPException
import json
import os
import socket
from pathlib import Path
import threading
import time
from uuid import UUID, uuid4

from jarvis.models.profiles import PROFILE_PATH, load_profile, load_profiles, verify_artifact


def profiles():
    return list(load_profiles(os.getenv('JARVIS_MODEL_REGISTRY') or PROFILE_PATH))


def saved_profile(directory, fallback):
    path = Path(directory) / "active-profile.json"
    return load_profile(json.loads(path.read_text())["profile"]).id if path.exists() else fallback


def ready_profile(port, profile):
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    expired = threading.Event()
    sockets = []
    def abort():
        expired.set()
        for active in sockets:
            try:
                active.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        connection.close()
    timer = threading.Timer(2, abort)
    timer.daemon = True
    timer.start()
    try:
        connection.connect()
        sockets.append(connection.sock)
        connection.request("GET", "/health")
        response = connection.getresponse()
        if response.status != 200:
            return False
        response.read(4096)
        if connection.sock is None:
            connection.connect()
            sockets.append(connection.sock)
        connection.request("GET", "/props")
        response = connection.getresponse()
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            return False
        import hashlib
        data = json.loads(raw)
        template = data.get("chat_template")
        return (not expired.is_set() and isinstance(template, str) and hashlib.sha256(template.encode()).hexdigest() == getattr(profile,'runtime_template_sha256',profile.template_sha256)
                and data.get("default_generation_settings", {}).get("n_ctx") == profile.context_tokens
                and (data.get("model_alias") == profile.alias or profile.alias in data.get("model_aliases", [])))
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, HTTPException):
        return False
    finally:
        timer.cancel()
        timer.join()
        connection.close()


class ModelControl:
    def __init__(self, server, child_factory, directory, models, memory_mib, activation_timeout=120,
                 clock=time.monotonic, confirmation_ttl=5, probe_interval=.5):
        self.server, self.factory = server, child_factory
        self.directory, self.models = Path(directory), Path(models)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.memory_mib, self.timeout = memory_mib, activation_timeout
        self.lock = threading.Lock()
        if not hasattr(server, "identity_lock"):
            server.identity_lock = threading.RLock()
        self.clock, self.confirmation_ttl, self.probe_interval = clock, confirmation_ttl, probe_interval
        if confirmation_ttl <= 0 or probe_interval <= 0:
            raise ValueError("Plazos de salud inválidos.")
        self.probe_lock = threading.Lock()
        self.probe_sequence = 0
        self.observation = None
        self.probe_in_flight = False
        self.operation = None
        self.worker = None
        self.observer = None
        self.confirmed = None
        self.operations = {}
        journal = self.directory / "activation-operations.json"
        if journal.exists():
            records = json.loads(journal.read_text())["operations"]
            for record in records[-32:]:
                if record["stage"] in ("verifying", "loading", "rolling_back"):
                    record.update(stage="interrupted", error="runtime_restarted")
                self.operations[record["id"]] = record
            self.operation = next(reversed(self.operations.values()), None)
        self.shutdown = threading.Event()

    def view(self):
        # Only small metadata locks. No file IO, probe, checksum or lifecycle lock.
        with self.server.identity_lock:
            child, profile = self.server.child, self.server.profile
            snapshot = child.snapshot()
            with self.lock:
                operation = dict(self.operation) if self.operation else None
                confirmed, observation = self.confirmed, self.observation
                in_flight = self.probe_in_flight
        now = self.clock()
        current = bool(observation and observation["child"] is child and
                       observation["generation"] == snapshot.get("generation") and observation["profile"] is profile)
        age = max(0, now - observation["checked_at"]) if current else None
        confirmation_age = max(0, now - confirmed[3]) if confirmed else None
        availability, reason = "unknown", "not_checked"
        if not snapshot.get("running"):
            availability, reason = "unavailable", "process_not_running"
        elif current:
            if age >= self.confirmation_ttl:
                reason = "confirmation_expired" if observation["available"] == "ready" else "probe_expired"
            else:
                availability, reason = observation["available"], observation["reason"]
        active = profile if snapshot.get("running") and current and availability == "ready" else None
        state = availability
        if operation and operation["stage"] in ("verifying", "loading", "rolling_back"):
            state = "restoring" if operation["stage"] == "rolling_back" else "loading"
        elif self.server.generation_lock.locked() and snapshot.get("running"):
            state = "busy"
        elif not snapshot.get("running"):
            state = snapshot.get("state", "unavailable")
        elif not current and snapshot.get("state") in ("verifying", "loading"):
            state = "loading"
        readiness = {"status": availability, "reason": reason, "probe_age_seconds": age,
                     "confirmation_age_seconds": confirmation_age, "ttl_seconds": self.confirmation_ttl,
                     "probe_in_flight": in_flight, "current_generation_confirmed": bool(
                         confirmed and confirmed[0] is child and confirmed[1] == snapshot.get("generation"))}
        return {"active": active.id if active else None, "active_profile": active.summary() if active else None,
                "last_confirmed_profile": confirmed[2].summary() if confirmed else None,
                "last_confirmed_generation": confirmed[1] if confirmed else None,
                "configured": profile.id, "operation": operation,
                "runtime": {**snapshot, "state": state}, "readiness": readiness}

    def status(self):
        view = self.view()
        with self.lock:
            recent = [dict(item) for item in self.operations.values()]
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
        return {**view, "operations": recent, "profiles": available,
                "deployment": {"memory_mib": self.memory_mib, "restart_required": ["threads", "memory", "context"]}}

    def activate(self, profile_id, operation_id=None):
        profile = load_profile(profile_id)
        if operation_id is not None and not isinstance(operation_id, str):
            raise ValueError("ID de operación inválido.")
        operation_id = str(UUID(operation_id)) if operation_id is not None else str(uuid4())
        if profile.deployment_memory_mib > self.memory_mib:
            raise ValueError("Perfil supera el límite de memoria del despliegue; requiere reinicio del operador.")
        with self.lock:
            if operation_id in self.operations:
                existing = self.operations[operation_id]
                if existing["target"] != profile.id:
                    raise ValueError("ID de operación utilizado para otro perfil.")
                return dict(existing)
            if not self.server.generation_lock.acquire(blocking=False):
                raise BlockingIOError("Runtime ocupado; terminar o cancelar la petición antes de activar.")
            self.operation = {"id": operation_id, "stage": "verifying", "target": profile.id, "error": None}
            self.operations[operation_id] = self.operation
            while len(self.operations) > 32:
                del self.operations[next(iter(self.operations))]
            accepted = dict(self.operation)
            self.worker = threading.Thread(target=self._activate, args=(profile,), daemon=True)
            self.worker.start()
        # Acknowledge without snapshot, file IO, or waiting for the worker.
        return accepted

    def _stage(self, stage, error=None):
        with self.lock:
            self.operation.update(stage=stage, error=error)
        self._journal()

    def _journal(self):
        with self.lock:
            records = [dict(item) for item in self.operations.values()]
        self._atomic("activation-operations.json", {"version": 1, "operations": records})

    def confirm(self, child, profile, generation):
        with self.lock:
            self.probe_sequence += 1
            sequence = self.probe_sequence
        return self._record_probe(child, profile, generation, sequence, True, False)

    def _record_probe(self, child, profile, generation, sequence, success, busy):
        with self.server.identity_lock:
            snapshot = child.snapshot()
            if (child is not self.server.child or profile is not self.server.profile or
                    generation != snapshot.get("generation") or not snapshot.get("running")):
                return False
            with self.lock:
                if self.observation and sequence <= self.observation["sequence"]:
                    return False
                now = self.clock()
                available = "ready" if success else "unknown" if busy else "unavailable"
                self.observation = {"child": child, "generation": generation, "profile": profile,
                                    "sequence": sequence, "checked_at": now, "available": available,
                                    "reason": "validated" if success else "probe_failed_while_busy" if busy else "probe_failed"}
                if success:
                    self.confirmed = (child, generation, profile, now)
        # This record is keyed to identity AND generation, including cancellation
        # on the same Child object. A later generation can never consume it.
        return success

    def _busy(self):
        with self.lock:
            activating = self.operation and self.operation["stage"] in ("verifying", "loading", "rolling_back")
        return self.server.generation_lock.locked() and not activating

    def probe_once(self):
        if self._busy() or not self.probe_lock.acquire(blocking=False):
            return False  # Busy is not a crash; fresh confirmation may simply expire.
        try:
            with self.server.identity_lock:
                child, profile = self.server.child, self.server.profile
                snapshot = child.snapshot()
                if not snapshot.get("running"):
                    return False
                with self.lock:
                    self.probe_sequence += 1
                    sequence = self.probe_sequence
                    self.probe_in_flight = True
            success = ready_profile(self.server.upstream_port, profile)
            return self._record_probe(child, profile, snapshot["generation"], sequence, success, self._busy())
        finally:
            with self.lock:
                self.probe_in_flight = False
            self.probe_lock.release()

    def start_observer(self):
        def observe():
            while not self.shutdown.is_set():
                self.probe_once()
                self.shutdown.wait(self.probe_interval)
        self.observer = threading.Thread(target=observe, name="runtime-readiness", daemon=True)
        self.observer.start()

    def _wait(self, profile):
        deadline = time.monotonic() + self.timeout
        while not self.shutdown.is_set() and time.monotonic() < deadline:
            if self.probe_once() and self.view()["active"] == profile.id:
                return
            if not self.server.child.snapshot().get("running"):
                raise RuntimeError("runtime_unavailable")
            time.sleep(.2)
        raise TimeoutError("activation_timeout")

    def _replace(self, profile):
        self.server.child.stop()
        if self.shutdown.is_set():
            raise RuntimeError("shutdown")
        if getattr(self.server.child, "process", None) is not None:
            raise RuntimeError("previous_child_still_running")
        replacement = self.factory(profile)
        with self.server.identity_lock:
            self.server.child, self.server.profile = replacement, profile
        if self.shutdown.is_set():
            self.server.child.stop()
            raise RuntimeError("shutdown")
        if not self.server.child.start():
            raise RuntimeError("verified_launch_failed")
        self.server.child.start_monitor()
        self._wait(profile)

    def _save(self, profile):
        self._atomic("active-profile.json", {"profile": profile.id})

    def _atomic(self, name, payload):
        target = self.directory / name
        temp = self.directory / ("active-" + uuid4().hex + ".tmp")
        try:
            with temp.open("x", encoding="utf-8") as output:
                json.dump(payload, output)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)

    def _activate(self, profile):
        previous = self.server.profile
        changed = False
        try:
            # Persist acceptance before any destructive work; retries after restart
            # return interrupted, never silently launch the same operation twice.
            self._journal()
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
        if self.observer:
            self.observer.join(timeout=5)
