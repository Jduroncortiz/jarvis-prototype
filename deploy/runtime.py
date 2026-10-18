"""Unprivileged supervisor/proxy. It can only terminate its own llama child."""
import hashlib
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import hmac
import os
from pathlib import Path
import subprocess
import threading
import time
from jarvis.models.profiles import DEFAULT_PROFILE, load_profile, verify_artifact
from jarvis.models.control import ModelControl, saved_profile
from jarvis.security import AccessPolicy


def verify_model(model, lock):
    verify_artifact(model, lock["model_bytes"], lock["model_sha256"])


class Child:
    def __init__(self, command, model, model_lock, retry_limit=3, retry_delay=2, clock=time.monotonic):
        self.command = command
        self.model, self.model_lock = model, model_lock
        self.process = None
        self.lock = threading.Lock()
        self.status_lock = threading.Lock()
        self.cached_status = {"generation": 0, "state": "unavailable", "restarts": 0,
                              "recovery_attempts": 0, "running": False}
        self.ready_generation = None
        self.restarts = 0
        self.generation = 0
        self.state = "unavailable"
        self.retry_limit, self.retry_delay = retry_limit, retry_delay
        self.clock = clock
        self.recovery_attempts = 0
        self.retry_at = None
        self.shutdown = threading.Event()
        self.monitor = None

    def _event(self, event, **fields):
        print(json.dumps({"event": event, "generation": self.generation,
                          "profile_id": self.model_lock.get("profile_id"), **fields}), flush=True)

    def _diagnostics(self, process, generation):
        # Drain output, but emit only fixed categories, never raw runtime text.
        categories = {
            "memory_failure": (b"out of memory", b"bad_alloc", b"cannot allocate memory"),
            "model_load_failure": (b"failed to load model", b"error loading model", b"failed to open"),
            "argument_failure": (b"invalid argument", b"unrecognized argument", b"unknown argument"),
        }
        reported = set()
        try:
            while line := process.stdout.readline(4096):
                for category, markers in categories.items():
                    if category not in reported and any(marker in line.lower() for marker in markers):
                        reported.add(category)
                        print(json.dumps({"event": "runtime_diagnostic", "generation": generation,
                                          "profile_id": self.model_lock.get("profile_id"),
                                          "category": category}), flush=True)
        except (OSError, ValueError):
            pass
        finally:
            process.stdout.close()

    def _launch(self, reason):
        # The only Popen path, including all recovery and cancellation launches.
        self.state = "verifying"
        self._publish()
        try:
            verify_model(self.model, self.model_lock)
        except (OSError, ValueError) as error:
            self.state = "unavailable"
            self.retry_at = None  # Invalid/missing model requires operator intervention.
            self._event("model_verification_failed", reason=reason,
                        failure="missing_or_unreadable" if isinstance(error, OSError) else str(error),
                        errno=getattr(error, "errno", None))
            self._publish()
            return False
        try:
            if self.shutdown.is_set():
                return False
            self.process = subprocess.Popen(self.command, stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT)
        except OSError as error:
            self.state = "unavailable"
            self._event("runtime_spawn_failed", reason=reason, errno=error.errno)
            self._schedule_recovery()
            self._publish()
            return False
        self.generation += 1
        if self.generation > 1:
            self.restarts += 1
        self.state = "loading"
        self.retry_at = None
        self._publish()
        self._event("runtime_started", reason=reason, pid=self.process.pid,
                    commit=self.model_lock.get("llama_commit"), attempts=self.recovery_attempts)
        threading.Thread(target=self._diagnostics, args=(self.process, self.generation), daemon=True).start()
        return True

    def _schedule_recovery(self):
        if self.recovery_attempts >= self.retry_limit:
            self.state = "exhausted"
            self.retry_at = None
            self._event("runtime_recovery_exhausted", attempts=self.recovery_attempts)
        else:
            self.retry_at = self.clock() + self.retry_delay
            self._event("runtime_recovery_scheduled", delay_seconds=self.retry_delay,
                        next_attempt=self.recovery_attempts + 1)

    def _observe_exit(self):
        if self.process is None:
            return
        code = self.process.poll()
        if code is None:
            return
        self.process.wait()
        self.process = None
        self.state = "unavailable"
        self._event("runtime_unexpected_exit", exit_code=code,
                    signal=-code if code < 0 else None)
        self._schedule_recovery()

    def start(self):
        with self.lock:
            if not self.shutdown.is_set() and self.process is None:
                return self._launch("startup")
            return False

    def restart(self, expected_generation):
        with self.lock:
            if self.shutdown.is_set() or expected_generation != self.generation:
                return False
            self._observe_exit()
            if self.process is None:
                return False  # A crash already owns its bounded recovery sequence.
            if not self._stop("cancel"):
                return False
            return self._launch("cancel")

    def tick(self):
        with self.lock:
            if self.shutdown.is_set():
                return
            self._observe_exit()
            if self.retry_at is not None and self.clock() >= self.retry_at:
                self.recovery_attempts += 1
                self._launch("recovery")
            self._publish()

    def start_monitor(self):
        def monitor():
            while not self.shutdown.wait(.1):
                self.tick()
        self.monitor = threading.Thread(target=monitor, daemon=True)
        self.monitor.start()

    def snapshot(self):
        # Never acquire the lifecycle lock: checksum/start/stop may take minutes.
        with self.status_lock:
            return dict(self.cached_status)

    def _publish(self):
        running = self.state == "loading" and self.process is not None and self.process.poll() is None
        with self.status_lock:
            if not running:
                self.ready_generation = None
            self.cached_status = {"generation": self.generation,
                                  "state": "ready" if running and self.ready_generation == self.generation else self.state,
                                  "restarts": self.restarts, "recovery_attempts": self.recovery_attempts,
                                  "running": running}

    def mark_ready(self, generation):
        with self.status_lock:
            if self.cached_status["running"] and self.cached_status["generation"] == generation:
                self.ready_generation = generation
                self.cached_status["state"] = "ready"
                return True
            return False

    def connect(self, connection):
        with self.lock:
            self._observe_exit()
            if self.process is None or self.state != "loading":
                raise ConnectionError("runtime_unavailable")
            connection.connect()
            return self.generation

    def _stop(self, reason):
        if self.process is not None:
            try:
                self.process.terminate()
                self.process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                try:
                    self.process.kill()
                    self.process.wait(timeout=0.5)
                except (OSError, subprocess.TimeoutExpired):
                    self.state = "unavailable"
                    self._event("runtime_stop_failed", reason=reason)
                    self._publish()
                    return False  # Never launch a second child while the old one may live.
            except ProcessLookupError:
                self.process.wait()
            self._event("runtime_intentional_exit", reason=reason, exit_code=self.process.returncode)
            self.process = None
        self._publish()
        return True

    def stop(self):
        self.shutdown.set()
        if self.monitor is not None:
            self.monitor.join(timeout=2)
        with self.lock:
            self.retry_at = None
            self._stop("shutdown")
            self.state = "unavailable"
            self._publish()


class RuntimeServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, child, upstream_port=8082, watchdog=302, profile=None):
        super().__init__(address, Handler)
        self.child = child
        self.profile = profile
        self.upstream_port = upstream_port
        self.watchdog = watchdog
        self.active_id = None
        self.active_generation = None
        self.state_lock = threading.Lock()
        self.identity_lock = threading.RLock()
        self.generation_lock = threading.Lock()
        self.control = None
        self.access = None
        self.manager_key = None

    def cancel(self, request_id):
        with self.state_lock:
            if request_id != self.active_id or self.active_id is None:
                return False
            self.child.restart(self.active_generation)
            self.active_id = None
            return True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass

    def do_GET(self):
        if self.path == "/control" and self.server.control:
            if not self.server.access.allows(self.headers):
                self.send_json({"error": "unauthorized"}, 403)
            else:
                self.send_json(self.server.control.status())
            return
        if self.path != "/health":
            self.send_json({"error": "not_found"}, 404)
            return
        if self.server.control:
            view = self.server.control.view()
            ready = view["readiness"]["status"] == "ready"
            self.send_json({"status": "ok" if ready else view["readiness"]["status"],
                            "profile": view["active_profile"], "last_confirmed_profile": view["last_confirmed_profile"],
                            "readiness": view["readiness"], **view["runtime"]}, 200 if ready else 503)
            return
        child, profile = self.server.child, self.server.profile
        snapshot = child.snapshot()
        if not snapshot["running"]:
            self.send_json({"status": "unavailable", **snapshot}, 503)
            return
        try:
            connection = HTTPConnection("127.0.0.1", self.server.upstream_port, timeout=1)
            connection.request("GET", "/health")
            response = connection.getresponse()
            ready = response.status == 200
            response.read(4096)
            if ready and profile is not None:
                connection.request("GET", "/props")
                props_response = connection.getresponse()
                props = json.loads(props_response.read(65537))
                template = props.get("chat_template")
                ready = (props_response.status == 200 and isinstance(template, str) and
                         hashlib.sha256(template.encode()).hexdigest() == getattr(profile,'runtime_template_sha256',profile.template_sha256) and
                         props.get("default_generation_settings", {}).get("n_ctx") == profile.context_tokens and
                         (props.get("model_alias") == profile.alias or profile.alias in props.get("model_aliases", [])))
        except (OSError, HTTPException, ValueError, AttributeError, TypeError, RecursionError):
            ready = False
        finally:
            connection.close()
        if ready:
            ready = child.mark_ready(snapshot["generation"])
            snapshot = child.snapshot()
        self.send_json({"status": "ok" if ready else "unavailable",
                        "profile": profile.summary() if profile else None,
                        **snapshot, "state": "ready" if ready else "unavailable"}, 200 if ready else 503)

    def do_POST(self):
        if self.path == "/activate" and (not self.server.control or not self.server.access.allows(self.headers)):
            self.send_json({"error": "unauthorized"}, 403)
            return
        if self.path == '/activate' and self.server.manager_key is not None:
            supplied=self.headers.get_all('X-Jarvis-Manager-Key',[])
            if len(supplied)!=1 or not supplied[0].isascii() or not hmac.compare_digest(supplied[0],self.server.manager_key):
                self.send_json({'error':'manager_activation_required'},403)
                return
        if self.path not in ("/activate", "/cancel", "/v1/chat/completions", "/v1/chat/completions/input_tokens"):
            self.send_json({"error": "not_found"}, 404)
            return
        try:
            length = self.headers.get("Content-Length", "")
            if not length.isascii() or not length.isdigit() or len(length) > 8:
                raise ValueError()
            length = int(length)
            if length > 128 * 1024:
                self.send_json({"error": "body_too_large"}, 413)
                return
            self.connection.settimeout(5)
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError()
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise ValueError()
        except (ValueError, OSError, RecursionError):
            self.send_json({"error": "invalid_body"}, 400)
            return
        if self.path == "/cancel":
            self.send_json({"cancelled": self.server.cancel(payload.get("request_id"))})
            return
        if self.path == "/activate":
            try:
                operation = self.server.control.activate(payload.get("profile"), payload.get("operation_id"))
                self.send_json(operation, 202)
            except BlockingIOError:
                self.send_json({"error": "busy"}, 429)
            except (ValueError, TypeError):
                self.send_json({"error": "invalid_profile_or_memory"}, 400)
            return
        if self.server.profile is not None:
            profile = self.server.profile
            expected = profile.payload("", "")
            if (payload.get("model") != profile.alias or
                type(payload.get("max_tokens")) is not int or not 1 <= payload["max_tokens"] <= getattr(profile, "max_output_tokens", profile.output_tokens) or
                payload.get("chat_template_kwargs") != expected.get("chat_template_kwargs") or
                payload.get("reasoning_effort") != expected.get("reasoning_effort")):
                self.send_json({"error": "profile_mismatch"}, 400)
                return
        # One upstream operation at a time; tokenization cannot race a restart.
        timeout_header = self.headers.get_all('X-Request-Timeout-Ms', [])
        if len(timeout_header) > 1 or (timeout_header and (not timeout_header[0].isascii() or not timeout_header[0].isdigit() or len(timeout_header[0]) > 6)):
            self.send_json({'error': 'invalid_deadline'}, 400)
            return
        timeout = min(self.server.watchdog, int(timeout_header[0])/1000 if timeout_header else 122)
        if not 0 < timeout <= 302:
            self.send_json({'error': 'invalid_deadline'}, 400)
            return
        if not self.server.generation_lock.acquire(blocking=False):
            self.send_json({"error": "busy"}, 429)
            return
        request_id = self.headers.get("X-Request-ID") or "token-count"
        timer = None
        streaming = False
        connection = HTTPConnection("127.0.0.1", self.server.upstream_port,
                                    timeout=timeout)
        try:
            with self.server.state_lock:
                connection.timeout = 2
                generation = self.server.child.connect(connection)
                connection.sock.settimeout(timeout)
                self.server.active_id = request_id
                self.server.active_generation = generation
            timer = threading.Timer(timeout, self.server.cancel, args=(request_id,))
            timer.daemon = True
            timer.start()
            connection.request("POST", self.path, body, {"Content-Type": "application/json"})
            response = connection.getresponse()
            if payload.get("stream") is True and self.path == "/v1/chat/completions" and response.status == 200:
                if not response.getheader("Content-Type", "").startswith("text/event-stream"):
                    raise ValueError("invalid_stream")
                streaming = True
                self.close_connection = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                total = 0
                while line := response.readline(16385):
                    total += len(line)
                    if len(line) > 16384 or total > 256 * 1024:
                        raise ValueError("stream_too_large")
                    self.wfile.write(line)
                    self.wfile.flush()
                return
            # Internal proxy deliberately buffers; TTFT is measured on the child itself.
            raw = response.read(256 * 1024 + 1)
            if len(raw) > 256 * 1024:
                self.send_json({"error": "upstream_too_large"}, 502)
                return
            self.send_json(json.loads(raw), response.status)
        except (OSError, ValueError, HTTPException) as error:
            # Socket expiry may beat the watchdog timer. Cancel while this
            # request still owns active_id, before finally releases the slot.
            if streaming or isinstance(error, TimeoutError):
                self.server.cancel(request_id)
            if not streaming:
                self.send_json({"error": "runtime_timeout" if isinstance(error, TimeoutError) else "runtime_unavailable"},
                               504 if isinstance(error, TimeoutError) else 503)
        finally:
            if timer:
                timer.cancel()
                timer.join(timeout=2)
            connection.close()
            with self.server.state_lock:
                if self.server.active_id == request_id:
                    self.server.active_id = None
            self.server.generation_lock.release()


def main():
    lock = json.loads(Path("/app/config/local-cpu-lock.json").read_text())
    profile = load_profile(os.getenv("JARVIS_MODEL_PROFILE", DEFAULT_PROFILE))
    control_dir = os.getenv("JARVIS_RUNTIME_STATE_DIR")
    if control_dir:
        profile = load_profile(saved_profile(control_dir, profile.id))
    budget = int(os.getenv("JARVIS_RUNTIME_MEMORY_MIB", str(profile.deployment_memory_mib)))
    if (budget < profile.deployment_memory_mib if control_dir else budget != profile.deployment_memory_mib):
        raise ValueError("Presupuesto de memoria incoherente con el perfil; usar scripts/profile_env.py.")
    model = Path("/models") / profile.model_file
    command = profile.runtime_command(model, int(os.getenv("LLAMA_THREADS", str(lock["cpu_threads"]))))
    child = Child(command, model, {**profile.artifact(), "llama_commit": lock["llama_commit"]})
    server = RuntimeServer(("0.0.0.0", 8081), child, profile=profile)
    if control_dir:
        server.access = AccessPolicy(os.environ["JARVIS_ADMIN_TOKEN_FILE"], os.getenv("JARVIS_PUBLIC_ORIGIN", "http://jarvis.home"))
        if os.getenv('JARVIS_MANAGER_CONTROL_KEY_FILE'):
            server.manager_key=AccessPolicy(os.environ['JARVIS_MANAGER_CONTROL_KEY_FILE'],server.access.origin).token
        def factory(selected):
            path = Path("/models") / selected.model_file
            return Child(selected.runtime_command(path, int(os.getenv("LLAMA_THREADS", str(lock["cpu_threads"])))),
                         path, {**selected.artifact(), "llama_commit": lock["llama_commit"]})
        server.control = ModelControl(server, factory, control_dir, "/models", budget)
        server.control.start_observer()
    child.start_monitor()
    launcher = threading.Thread(target=child.start, name="runtime-startup", daemon=True)
    launcher.start()
    try:
        server.serve_forever()
    finally:
        if server.control:
            server.control.close()
        server.child.stop()
        server.server_close()


if __name__ == "__main__":
    main()
