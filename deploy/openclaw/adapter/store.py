from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol


TERMINAL_STATES = frozenset({"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"})
ALL_STATES = frozenset({
    "ACCEPTED",
    "SUBMITTING",
    "SUBMISSION_UNCERTAIN",
    "QUEUED",
    "STARTING",
    "RUNNING",
    "PAUSED",
    "CANCELLING",
    "MISSING_UPSTREAM",
    *TERMINAL_STATES,
})


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_now_epoch() -> int:
    return int(datetime.now(timezone.utc).timestamp())


class AdapterError(Exception):
    def __init__(self, http_status: int, code: str, message: str, *, retryable: bool = False, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.http_status = http_status
        self.code = code
        self.message = message
        self.retryable = retryable
        self.details = details or {}


class UpstreamDriver(Protocol):
    def submit_execution(self, execution: dict[str, Any]) -> dict[str, Any]: ...
    def stop_execution(self, execution: dict[str, Any]) -> dict[str, Any]: ...


class DisabledUpstreamDriver:
    """Controlled fixture driver used while production_dispatch_enabled is False."""

    def __init__(self) -> None:
        self.submit_calls: list[str] = []
        self.stop_calls: list[str] = []

    def submit_execution(self, execution: dict[str, Any]) -> dict[str, Any]:
        self.submit_calls.append(execution["execution_id"])
        return {
            "state": "QUEUED",
            "upstream_ids": {
                "start_task_id": f"fixture_st_{execution['execution_id'][-8:]}",
                "conversation_id": None,
                "sandbox_container_id": None,
            },
        }

    def stop_execution(self, execution: dict[str, Any]) -> dict[str, Any]:
        self.stop_calls.append(execution["execution_id"])
        return {"stop_accepted": True, "terminated": False}


@dataclass
class ExecutionStore:
    db_path: str
    upstream: UpstreamDriver | None = None
    production_dispatch_enabled: bool = False
    auto_dispatch: bool = True

    def __post_init__(self) -> None:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        if self.upstream is None:
            self.upstream = DisabledUpstreamDriver()
        self._db_lock = threading.RLock()
        self._exec_locks: dict[str, threading.Lock] = {}
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        with self._db_lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._init_schema()

    def close(self) -> None:
        with self._db_lock:
            self._conn.close()

    def _lock_for(self, execution_id: str) -> threading.Lock:
        with self._db_lock:
            lk = self._exec_locks.get(execution_id)
            if lk is None:
                lk = threading.Lock()
                self._exec_locks[execution_id] = lk
            return lk

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS auth_nonces (
                service_id TEXT NOT NULL,
                nonce TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                PRIMARY KEY (service_id, nonce)
            );

            CREATE TABLE IF NOT EXISTS repo_configs (
                config_rev TEXT PRIMARY KEY,
                projects_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS executions (
                execution_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                jarvis_task_id TEXT NOT NULL,
                attempt_number INTEGER NOT NULL,
                config_rev TEXT NOT NULL,
                target_json TEXT NOT NULL,
                prompt TEXT NOT NULL,
                constraints_json TEXT NOT NULL,
                requested_by_json TEXT NOT NULL,
                state TEXT NOT NULL,
                state_seq INTEGER NOT NULL,
                snapshot_rev INTEGER NOT NULL,
                deadline_exceeded INTEGER NOT NULL DEFAULT 0,
                termination_reason TEXT,
                connectivity TEXT NOT NULL DEFAULT 'REACHABLE',
                observed_at TEXT,
                last_reachable_at TEXT,
                upstream_ids_json TEXT NOT NULL,
                signals_json TEXT NOT NULL,
                reported_json TEXT NOT NULL,
                observed_json TEXT NOT NULL,
                failure_json TEXT,
                accepted_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT,
                cancel_requested_at TEXT,
                retained_from_seq INTEGER NOT NULL DEFAULT 1,
                UNIQUE (service_id, idempotency_key)
            );

            CREATE TABLE IF NOT EXISTS execution_events (
                execution_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                kind TEXT NOT NULL,
                summary TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (execution_id, seq),
                FOREIGN KEY (execution_id) REFERENCES executions(execution_id) ON DELETE CASCADE
            );
            """
        )

    # --- Atomic Nonce Replay Protection ---

    def check_and_record_nonce(self, service_id: str, nonce: str, now_epoch: int, ttl_seconds: int = 120) -> None:
        with self._db_lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                self._conn.execute("DELETE FROM auth_nonces WHERE expires_at <= ?;", (now_epoch,))
                self._conn.execute(
                    "INSERT INTO auth_nonces (service_id, nonce, expires_at) VALUES (?, ?, ?);",
                    (service_id, nonce, now_epoch + ttl_seconds),
                )
                self._conn.execute("COMMIT;")
            except sqlite3.IntegrityError:
                self._conn.execute("ROLLBACK;")
                raise AdapterError(401, "REPLAY_DETECTED", "Nonce has already been used within the replay window.")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

    # --- Authoritative Repository Config Snapshots ---

    def put_repository_config(self, config_rev: str, projects: list[dict[str, Any]]) -> dict[str, Any]:
        if not config_rev or not isinstance(projects, list):
            raise AdapterError(400, "INVALID_CONFIG", "config_rev and projects list are required.")
        now = utc_now_iso()
        with self._db_lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                self._conn.execute("UPDATE repo_configs SET is_active = 0 WHERE is_active = 1;")
                self._conn.execute(
                    """
                    INSERT INTO repo_configs (config_rev, projects_json, created_at, is_active)
                    VALUES (?, ?, ?, 1)
                    ON CONFLICT(config_rev) DO UPDATE SET
                        projects_json = excluded.projects_json,
                        is_active = 1;
                    """,
                    (config_rev, json.dumps(projects), now),
                )
                self._conn.execute("COMMIT;")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise
        return {"contract_version": "1.2", "active_config_rev": config_rev, "project_count": len(projects), "updated_at": now}

    def get_active_config(self) -> tuple[str | None, list[dict[str, Any]]]:
        with self._db_lock:
            row = self._conn.execute("SELECT config_rev, projects_json FROM repo_configs WHERE is_active = 1;").fetchone()
            if not row:
                return None, []
            return row["config_rev"], json.loads(row["projects_json"])

    def _validate_target_against_active_config(self, target: dict[str, Any]) -> None:
        active_rev, projects = self.get_active_config()
        req_rev = target.get("config_rev")
        if not active_rev or req_rev != active_rev:
            raise AdapterError(
                409,
                "CONFIG_REVISION_NOT_ACTIVE",
                "Target config_rev does not match currently active repository configuration.",
                details={"requested_config_rev": req_rev, "active_config_rev": active_rev},
            )
        alias = target.get("project_alias")
        repo = target.get("repository")
        branch = target.get("base_branch")
        for proj in projects:
            if (
                proj.get("project_alias") == alias
                and proj.get("repository") == repo
                and branch in proj.get("allowed_base_branches", [])
            ):
                return
        raise AdapterError(
            409,
            "CONFIG_REVISION_MISMATCH",
            "Target project_alias, repository, or base_branch is not authorized in active config_rev.",
            details={"config_rev": active_rev, "target": target},
        )

    # --- Restart Recovery ---

    def recover_on_startup(self) -> dict[str, list[str]]:
        """Reconcile in-flight rows after restart without duplicating upstream execution."""
        uncertain: list[str] = []
        queued_for_dispatch: list[str] = []
        now = utc_now_iso()
        with self._db_lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                rows = self._conn.execute(
                    "SELECT execution_id, state, state_seq, snapshot_rev, failure_json FROM executions WHERE state NOT IN (?, ?, ?, ?);",
                    tuple(TERMINAL_STATES),
                ).fetchall()
                for row in rows:
                    eid = row["execution_id"]
                    if row["state"] == "SUBMITTING":
                        failure = {
                            "code": "SUBMISSION_UNCERTAIN",
                            "message": "Adapter restarted while upstream submission was in flight; automatic redispatch prohibited.",
                            "reconciliation_required": True,
                        }
                        self._conn.execute(
                            """
                            UPDATE executions
                            SET state = 'SUBMISSION_UNCERTAIN',
                                state_seq = ?,
                                snapshot_rev = ?,
                                failure_json = ?,
                                updated_at = ?
                            WHERE execution_id = ?;
                            """,
                            (row["state_seq"] + 1, row["snapshot_rev"] + 1, json.dumps(failure), now, eid),
                        )
                        uncertain.append(eid)
                    elif row["state"] == "ACCEPTED":
                        queued_for_dispatch.append(eid)
                self._conn.execute("COMMIT;")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

        if self.auto_dispatch:
            for eid in queued_for_dispatch:
                self.dispatch_accepted_execution(eid)

        return {"marked_uncertain": uncertain, "requeued_accepted": queued_for_dispatch}

    # --- Submission, Idempotency & Async Dispatch ---

    def submit_execution(self, service_id: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        idem_key = payload.get("idempotency_key")
        if not idem_key or not isinstance(idem_key, str):
            raise AdapterError(400, "INVALID_REQUEST", "idempotency_key is required.")
        target = payload.get("target") or {}
        canonical_payload = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        payload_hash = hashlib.sha256(canonical_payload).hexdigest()

        with self._db_lock:
            existing = self._conn.execute(
                "SELECT * FROM executions WHERE service_id = ? AND idempotency_key = ?;",
                (service_id, idem_key),
            ).fetchone()
            if existing is not None:
                if existing["payload_hash"] != payload_hash:
                    raise AdapterError(
                        409,
                        "IDEMPOTENCY_PAYLOAD_MISMATCH",
                        "Idempotency key was already used with a different request payload.",
                        details={"existing_execution_id": existing["execution_id"]},
                    )
                return 200, self._format_accept_response(existing)

            self._validate_target_against_active_config(target)

            execution_id = f"exec_{uuid.uuid4()}"
            now = utc_now_iso()
            upstream_ids = {"start_task_id": None, "conversation_id": None, "sandbox_container_id": None}
            signals = {"quota_exhausted": False, "last_error": None}
            reported = {"agent_summary": None}
            observed = {
                "observation_completeness": {"git_inspected": False, "events_inspected": False},
                "artifacts": {
                    "resolved_base_commit_sha": None,
                    "branch_name": None,
                    "base_branch": target.get("base_branch"),
                    "head_commit_sha": None,
                    "commits_ahead": 0,
                    "files_changed": [],
                },
                "test_observations": [],
            }

            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                self._conn.execute(
                    """
                    INSERT INTO executions (
                        execution_id, service_id, idempotency_key, payload_hash,
                        jarvis_task_id, attempt_number, config_rev, target_json,
                        prompt, constraints_json, requested_by_json,
                        state, state_seq, snapshot_rev, deadline_exceeded,
                        connectivity, observed_at, last_reachable_at,
                        upstream_ids_json, signals_json, reported_json, observed_json,
                        accepted_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACCEPTED', 1, 1, 0, 'REACHABLE', ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        execution_id,
                        service_id,
                        idem_key,
                        payload_hash,
                        payload["jarvis_task_id"],
                        int(payload.get("attempt_number", 1)),
                        target["config_rev"],
                        json.dumps(target),
                        payload["prompt"],
                        json.dumps(payload.get("constraints") or {}),
                        json.dumps(payload.get("requested_by") or {}),
                        now,
                        now,
                        json.dumps(upstream_ids),
                        json.dumps(signals),
                        json.dumps(reported),
                        json.dumps(observed),
                        now,
                        now,
                    ),
                )
                self._conn.execute("COMMIT;")
            except sqlite3.IntegrityError:
                self._conn.execute("ROLLBACK;")
                row = self._conn.execute(
                    "SELECT * FROM executions WHERE service_id = ? AND idempotency_key = ?;",
                    (service_id, idem_key),
                ).fetchone()
                if row["payload_hash"] != payload_hash:
                    raise AdapterError(
                        409,
                        "IDEMPOTENCY_PAYLOAD_MISMATCH",
                        "Idempotency key was already used with a different request payload.",
                        details={"existing_execution_id": row["execution_id"]},
                    )
                return 200, self._format_accept_response(row)
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

            accepted_row = self._conn.execute(
                "SELECT * FROM executions WHERE execution_id = ?;", (execution_id,)
            ).fetchone()
            accept_body = self._format_accept_response(accepted_row)

        if self.auto_dispatch:
            threading.Thread(target=self.dispatch_accepted_execution, args=(execution_id,), daemon=True).start()

        return 202, accept_body

    def dispatch_accepted_execution(self, execution_id: str) -> dict[str, Any]:
        """Revalidate active config authorization, transition ACCEPTED->SUBMITTING, and call upstream."""
        with self._lock_for(execution_id):
            with self._db_lock:
                row = self._conn.execute("SELECT * FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
                if not row:
                    raise AdapterError(404, "EXECUTION_NOT_FOUND", "Execution not found.")
                if row["state"] != "ACCEPTED":
                    return self.get_execution_status(execution_id)

                target = json.loads(row["target_json"])
                now = utc_now_iso()
                try:
                    self._validate_target_against_active_config(target)
                except AdapterError as exc:
                    failure = {"code": "CONFIG_AUTHORIZATION_REVOKED", "message": exc.message, "details": exc.details}
                    self._conn.execute(
                        """
                        UPDATE executions
                        SET state = 'FAILED',
                            state_seq = ?,
                            snapshot_rev = ?,
                            termination_reason = 'CONFIG_AUTHORIZATION_REVOKED',
                            failure_json = ?,
                            completed_at = ?,
                            updated_at = ?
                        WHERE execution_id = ?;
                        """,
                        (row["state_seq"] + 1, row["snapshot_rev"] + 1, json.dumps(failure), now, now, execution_id),
                    )
                    return self.get_execution_status(execution_id)

                # Persist SUBMITTING before touching upstream so a crash leaves SUBMISSION_UNCERTAIN
                self._conn.execute(
                    """
                    UPDATE executions
                    SET state = 'SUBMITTING',
                        state_seq = ?,
                        snapshot_rev = ?,
                        updated_at = ?
                    WHERE execution_id = ?;
                    """,
                    (row["state_seq"] + 1, row["snapshot_rev"] + 1, now, execution_id),
                )
                exec_snapshot = self.get_execution_status(execution_id)
                exec_snapshot["target"] = target
                exec_snapshot["prompt"] = row["prompt"]
                exec_snapshot["constraints"] = json.loads(row["constraints_json"])

            assert self.upstream is not None
            upstream_res = self.upstream.submit_execution(exec_snapshot)
            now2 = utc_now_iso()
            with self._db_lock:
                cur = self._conn.execute("SELECT * FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
                if cur["state"] != "SUBMITTING":
                    return self.get_execution_status(execution_id)
                merged_ids = json.loads(cur["upstream_ids_json"])
                merged_ids.update(upstream_res.get("upstream_ids") or {})
                next_state = upstream_res.get("state", "QUEUED")
                if next_state not in ALL_STATES:
                    next_state = "QUEUED"
                failure_obj = upstream_res.get("failure")
                term_reason = upstream_res.get("termination_reason")
                completed_at = now2 if next_state in TERMINAL_STATES else None
                self._conn.execute(
                    """
                    UPDATE executions
                    SET state = ?,
                        state_seq = ?,
                        snapshot_rev = ?,
                        upstream_ids_json = ?,
                        failure_json = ?,
                        termination_reason = ?,
                        completed_at = COALESCE(?, completed_at),
                        observed_at = ?,
                        last_reachable_at = ?,
                        updated_at = ?
                    WHERE execution_id = ?;
                    """,
                    (
                        next_state,
                        cur["state_seq"] + 1,
                        cur["snapshot_rev"] + 1,
                        json.dumps(merged_ids),
                        json.dumps(failure_obj) if failure_obj else None,
                        term_reason,
                        completed_at,
                        now2,
                        now2,
                        now2,
                        execution_id,
                    ),
                )
            return self.get_execution_status(execution_id)

    # --- Cancellation & Race Resolution ---

    def request_cancel(self, execution_id: str, reason: str = "") -> tuple[int, dict[str, Any]]:
        should_call_upstream = False
        exec_for_stop: dict[str, Any] | None = None

        with self._lock_for(execution_id):
            with self._db_lock:
                row = self._conn.execute("SELECT * FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
                if not row:
                    raise AdapterError(404, "EXECUTION_NOT_FOUND", "Execution not found.")

                state = row["state"]
                # Terminal execution: return actual terminal state unchanged
                if state in TERMINAL_STATES:
                    return 200, {
                        "contract_version": "1.2",
                        "execution_id": execution_id,
                        "state": state,
                        "state_seq": row["state_seq"],
                        "snapshot_rev": row["snapshot_rev"],
                        "termination_reason": row["termination_reason"],
                        "cancel_ignored_already_terminal": True,
                    }

                # Already cancelling: idempotent 202 without duplicate stop operation
                if state == "CANCELLING":
                    return 202, {
                        "contract_version": "1.2",
                        "execution_id": execution_id,
                        "state": "CANCELLING",
                        "state_seq": row["state_seq"],
                        "snapshot_rev": row["snapshot_rev"],
                        "cancel_requested_at": row["cancel_requested_at"],
                    }

                now = utc_now_iso()
                new_seq = row["state_seq"] + 1
                new_rev = row["snapshot_rev"] + 1
                self._conn.execute(
                    """
                    UPDATE executions
                    SET state = 'CANCELLING',
                        state_seq = ?,
                        snapshot_rev = ?,
                        cancel_requested_at = ?,
                        updated_at = ?
                    WHERE execution_id = ?;
                    """,
                    (new_seq, new_rev, now, now, execution_id),
                )
                should_call_upstream = True
                exec_for_stop = self.get_execution_status(execution_id)

            if should_call_upstream and exec_for_stop is not None:
                assert self.upstream is not None
                stop_res = self.upstream.stop_execution(exec_for_stop)
                if stop_res.get("terminated"):
                    self.apply_upstream_observation(execution_id, {"state": "CANCELLED", "termination_reason": "CANCELLED_BY_USER"})

        with self._db_lock:
            cur = self._conn.execute("SELECT * FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
            return 202, {
                "contract_version": "1.2",
                "execution_id": execution_id,
                "state": cur["state"],
                "state_seq": cur["state_seq"],
                "snapshot_rev": cur["snapshot_rev"],
                "cancel_requested_at": cur["cancel_requested_at"],
            }

    def apply_upstream_observation(self, execution_id: str, obs: dict[str, Any]) -> dict[str, Any]:
        """Apply observed upstream state/freshness/signals/evidence with monotonic snapshot_rev."""
        with self._lock_for(execution_id):
            with self._db_lock:
                row = self._conn.execute("SELECT * FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
                if not row:
                    raise AdapterError(404, "EXECUTION_NOT_FOUND", "Execution not found.")

                cur_state = row["state"]
                if cur_state in TERMINAL_STATES:
                    return self.get_execution_status(execution_id)

                now = utc_now_iso()
                proposed_state = obs.get("state", cur_state)
                if proposed_state not in ALL_STATES:
                    raise AdapterError(400, "INVALID_STATE", f"Unknown state: {proposed_state}")

                # Race resolution: if CANCELLING and upstream completed before stop took effect, SUCCEEDED wins.
                # If upstream reports STOPPED/CANCELLED, settle as TIMED_OUT when deadline_exceeded else CANCELLED.
                deadline_exceeded = bool(obs.get("deadline_exceeded", row["deadline_exceeded"]))
                if proposed_state in ("CANCELLED", "TIMED_OUT"):
                    proposed_state = "TIMED_OUT" if deadline_exceeded else "CANCELLED"

                state_changed = proposed_state != cur_state
                new_state_seq = row["state_seq"] + (1 if state_changed else 0)
                new_snapshot_rev = row["snapshot_rev"] + 1

                connectivity = obs.get("connectivity", row["connectivity"])
                last_reachable = now if connectivity == "REACHABLE" else row["last_reachable_at"]

                upstream_ids = json.loads(row["upstream_ids_json"])
                if obs.get("upstream_ids"):
                    upstream_ids.update(obs["upstream_ids"])

                signals = json.loads(row["signals_json"])
                if obs.get("signals"):
                    signals.update(obs["signals"])

                reported = json.loads(row["reported_json"])
                if obs.get("reported"):
                    reported.update(obs["reported"])

                observed = json.loads(row["observed_json"])
                if obs.get("observed"):
                    for k, v in obs["observed"].items():
                        if isinstance(v, dict) and isinstance(observed.get(k), dict):
                            observed[k].update(v)
                        else:
                            observed[k] = v

                failure_json = row["failure_json"]
                if "failure" in obs:
                    failure_json = json.dumps(obs["failure"]) if obs["failure"] is not None else None

                term_reason = obs.get("termination_reason", row["termination_reason"])
                if proposed_state == "SUCCEEDED" and not term_reason:
                    term_reason = "AGENT_COMPLETED"
                elif proposed_state == "CANCELLED" and not term_reason:
                    term_reason = "CANCELLED_BY_USER"
                elif proposed_state == "TIMED_OUT" and not term_reason:
                    term_reason = "DEADLINE_EXCEEDED"

                completed_at = now if proposed_state in TERMINAL_STATES else row["completed_at"]

                self._conn.execute(
                    """
                    UPDATE executions
                    SET state = ?,
                        state_seq = ?,
                        snapshot_rev = ?,
                        deadline_exceeded = ?,
                        termination_reason = ?,
                        connectivity = ?,
                        observed_at = ?,
                        last_reachable_at = ?,
                        upstream_ids_json = ?,
                        signals_json = ?,
                        reported_json = ?,
                        observed_json = ?,
                        failure_json = ?,
                        completed_at = ?,
                        updated_at = ?
                    WHERE execution_id = ?;
                    """,
                    (
                        proposed_state,
                        new_state_seq,
                        new_snapshot_rev,
                        1 if deadline_exceeded else 0,
                        term_reason,
                        connectivity,
                        now,
                        last_reachable,
                        json.dumps(upstream_ids),
                        json.dumps(signals),
                        json.dumps(reported),
                        json.dumps(observed),
                        failure_json,
                        completed_at,
                        now,
                        execution_id,
                    ),
                )
        return self.get_execution_status(execution_id)

    # --- Event Log, Eviction & Gap Detection ---

    def append_event(self, execution_id: str, kind: str, summary: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock_for(execution_id):
            with self._db_lock:
                row = self._conn.execute("SELECT snapshot_rev FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
                if not row:
                    raise AdapterError(404, "EXECUTION_NOT_FOUND", "Execution not found.")
                max_row = self._conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) AS m FROM execution_events WHERE execution_id = ?;", (execution_id,)
                ).fetchone()
                next_seq = int(max_row["m"]) + 1
                now = utc_now_iso()
                self._conn.execute("BEGIN IMMEDIATE;")
                try:
                    self._conn.execute(
                        """
                        INSERT INTO execution_events (execution_id, seq, timestamp, kind, summary, payload_json)
                        VALUES (?, ?, ?, ?, ?, ?);
                        """,
                        (execution_id, next_seq, now, kind, summary, json.dumps(payload or {})),
                    )
                    self._conn.execute(
                        "UPDATE executions SET snapshot_rev = ?, updated_at = ? WHERE execution_id = ?;",
                        (row["snapshot_rev"] + 1, now, execution_id),
                    )
                    self._conn.execute("COMMIT;")
                except Exception:
                    self._conn.execute("ROLLBACK;")
                    raise
                return {"seq": next_seq, "timestamp": now, "kind": kind, "summary": summary}

    def evict_events_before(self, execution_id: str, new_retained_from_seq: int) -> None:
        with self._lock_for(execution_id):
            with self._db_lock:
                row = self._conn.execute("SELECT retained_from_seq FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
                if not row:
                    raise AdapterError(404, "EXECUTION_NOT_FOUND", "Execution not found.")
                self._conn.execute("BEGIN IMMEDIATE;")
                try:
                    self._conn.execute(
                        "DELETE FROM execution_events WHERE execution_id = ? AND seq < ?;",
                        (execution_id, new_retained_from_seq),
                    )
                    self._conn.execute(
                        "UPDATE executions SET retained_from_seq = ? WHERE execution_id = ?;",
                        (max(int(row["retained_from_seq"]), int(new_retained_from_seq)), execution_id),
                    )
                    self._conn.execute("COMMIT;")
                except Exception:
                    self._conn.execute("ROLLBACK;")
                    raise

    def get_events(self, execution_id: str, cursor: int = 0, limit: int = 50) -> dict[str, Any]:
        if cursor < 0:
            raise AdapterError(400, "INVALID_CURSOR", "cursor must be >= 0.")
        limit = max(1, min(200, int(limit)))
        with self._db_lock:
            row = self._conn.execute("SELECT retained_from_seq FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
            if not row:
                raise AdapterError(404, "EXECUTION_NOT_FOUND", "Execution not found.")
            retained_from = int(row["retained_from_seq"])
            # Gap detection applies to cursor=0 as well whenever earlier events were evicted
            if retained_from > 1 and cursor < retained_from - 1:
                raise AdapterError(
                    410,
                    "EVENT_CURSOR_EXPIRED",
                    "Requested cursor precedes retained event window; earlier events were evicted.",
                    details={
                        "requested_cursor": cursor,
                        "retained_from_seq": retained_from,
                        "evicted_before_seq": retained_from,
                    },
                )
            rows = self._conn.execute(
                """
                SELECT seq, timestamp, kind, summary
                FROM execution_events
                WHERE execution_id = ? AND seq > ?
                ORDER BY seq ASC
                LIMIT ?;
                """,
                (execution_id, cursor, limit + 1),
            ).fetchall()
            has_more = len(rows) > limit
            page = rows[:limit]
            events = [
                {"seq": int(r["seq"]), "timestamp": r["timestamp"], "kind": r["kind"], "summary": r["summary"]}
                for r in page
            ]
            next_cursor = str(events[-1]["seq"]) if events else str(cursor)
            return {
                "contract_version": "1.2",
                "execution_id": execution_id,
                "retained_from_seq": retained_from,
                "next_cursor": next_cursor,
                "has_more": has_more,
                "events": events,
            }

    # --- Queries ---

    def _format_accept_response(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "contract_version": "1.2",
            "execution_id": row["execution_id"],
            "jarvis_task_id": row["jarvis_task_id"],
            "attempt_number": int(row["attempt_number"]),
            "config_rev": row["config_rev"],
            "state": row["state"],
            "state_seq": int(row["state_seq"]),
            "snapshot_rev": int(row["snapshot_rev"]),
            "accepted_at": row["accepted_at"],
        }

    def get_execution_status(self, execution_id: str) -> dict[str, Any]:
        with self._db_lock:
            row = self._conn.execute("SELECT * FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
            if not row:
                raise AdapterError(404, "EXECUTION_NOT_FOUND", "Execution not found.")
            return {
                "contract_version": "1.2",
                "execution_id": row["execution_id"],
                "jarvis_task_id": row["jarvis_task_id"],
                "attempt_number": int(row["attempt_number"]),
                "config_rev": row["config_rev"],
                "state": row["state"],
                "state_seq": int(row["state_seq"]),
                "snapshot_rev": int(row["snapshot_rev"]),
                "deadline_exceeded": bool(row["deadline_exceeded"]),
                "termination_reason": row["termination_reason"],
                "observation": {
                    "connectivity": row["connectivity"],
                    "observed_at": row["observed_at"],
                    "last_reachable_at": row["last_reachable_at"],
                },
                "upstream_ids": json.loads(row["upstream_ids_json"]),
                "signals": json.loads(row["signals_json"]),
                "failure": json.loads(row["failure_json"]) if row["failure_json"] else None,
                "updated_at": row["updated_at"],
            }

    def get_execution_result(self, execution_id: str) -> dict[str, Any]:
        with self._db_lock:
            row = self._conn.execute("SELECT * FROM executions WHERE execution_id = ?;", (execution_id,)).fetchone()
            if not row:
                raise AdapterError(404, "EXECUTION_NOT_FOUND", "Execution not found.")
            if row["state"] not in TERMINAL_STATES:
                raise AdapterError(
                    409,
                    "EXECUTION_NOT_TERMINAL",
                    "Execution has not reached a terminal state.",
                    details={"state": row["state"], "snapshot_rev": int(row["snapshot_rev"])},
                )
            return {
                "contract_version": "1.2",
                "execution_id": row["execution_id"],
                "state": row["state"],
                "state_seq": int(row["state_seq"]),
                "snapshot_rev": int(row["snapshot_rev"]),
                "termination_reason": row["termination_reason"],
                "deadline_exceeded": bool(row["deadline_exceeded"]),
                "completed_at": row["completed_at"],
                "signals": json.loads(row["signals_json"]),
                "reported": json.loads(row["reported_json"]),
                "observed": json.loads(row["observed_json"]),
                "failure": json.loads(row["failure_json"]) if row["failure_json"] else None,
            }
