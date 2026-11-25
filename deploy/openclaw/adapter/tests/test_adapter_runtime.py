import concurrent.futures
import hashlib
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ADAPTER_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ADAPTER_DIR))

from server import ExecutionAdapterServer, compute_hmac_signature
from store import AdapterError, DisabledUpstreamDriver, ExecutionStore


def make_submission_payload(task_id: str, attempt: int = 1, config_rev: str = "rev_1", branch: str = "main") -> dict:
    return {
        "contract_version": "1.2",
        "idempotency_key": f"{task_id}:attempt:{attempt}",
        "jarvis_task_id": task_id,
        "attempt_number": attempt,
        "requested_by": {"jarvis_user_id": "usr_admin_01", "origin_interface": "web"},
        "target": {
            "project_alias": "hello-world",
            "repository": "Jduroncortiz/jarvis-hello-world",
            "base_branch": branch,
            "config_rev": config_rev,
        },
        "prompt": "Run tests and verify output.",
        "constraints": {"max_runtime_seconds": 300},
    }



class QueuedFixtureDriver:
    is_fixture_driver = True

    def __init__(self) -> None:
        self.submit_calls: list[str] = []
        self.stop_calls: list[str] = []

    def submit_execution(self, execution: dict) -> dict:
        self.submit_calls.append(execution["execution_id"])
        return {
            "state": "QUEUED",
            "upstream_ids": {
                "start_task_id": f"q_st_{execution['execution_id'][-8:]}",
                "conversation_id": None,
                "sandbox_container_id": None,
            },
        }

    def stop_execution(self, execution: dict) -> dict:
        self.stop_calls.append(execution["execution_id"])
        return {"stop_accepted": True, "terminated": False}


class TestDurableExecutionAdapter(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmpdir.name) / "adapter.sqlite3")
        self.driver = DisabledUpstreamDriver()
        self.store = ExecutionStore(
            db_path=self.db_path,
            upstream=self.driver,
            fixture_mode=True,
            production_dispatch_enabled=False,
            auto_dispatch=False,
        )
        self.store.put_repository_config(
            "rev_1",
            [{"project_alias": "hello-world", "repository": "Jduroncortiz/jarvis-hello-world", "allowed_base_branches": ["main"]}],
        )

    def tearDown(self) -> None:
        self.store.close()
        self.tmpdir.cleanup()

    def test_persistence_across_restart_and_uncertain_upstream_acceptance(self) -> None:
        # 1. Submit execution A (remains ACCEPTED) and execution B (simulates crash mid-SUBMITTING)
        _, res_a = self.store.submit_execution("jarvis-web", make_submission_payload("task_a"))
        _, res_b = self.store.submit_execution("jarvis-web", make_submission_payload("task_b"))
        eid_a = res_a["execution_id"]
        eid_b = res_b["execution_id"]

        # Simulate crash right after persisting SUBMITTING before upstream returned an ID
        self.store._conn.execute("UPDATE executions SET state = 'SUBMITTING', state_seq = 2, snapshot_rev = 2 WHERE execution_id = ?;", (eid_b,))
        self.store.close()

        # Reopen store on same SQLite file (simulating service restart)
        restarted_driver = QueuedFixtureDriver()
        restarted_store = ExecutionStore(
            db_path=self.db_path,
            upstream=restarted_driver,
            fixture_mode=True,
            production_dispatch_enabled=False,
            auto_dispatch=True,
        )
        try:
            recovery = restarted_store.recover_on_startup()
            self.assertIn(eid_b, recovery["marked_uncertain"])
            self.assertIn(eid_a, recovery["requeued_accepted"])

            # Uncertain upstream acceptance MUST NOT be redispatched automatically
            status_b = restarted_store.get_execution_status(eid_b)
            self.assertEqual(status_b["state"], "SUBMISSION_UNCERTAIN")
            self.assertTrue(status_b["failure"]["reconciliation_required"])
            self.assertEqual(restarted_driver.submit_calls, [eid_a])

            # Accepted task A was dispatched cleanly once
            status_a = restarted_store.get_execution_status(eid_a)
            self.assertEqual(status_a["state"], "QUEUED")
        finally:
            restarted_store.close()

    def test_concurrent_idempotent_submission_single_execution_and_conflict(self) -> None:
        payload = make_submission_payload("task_concurrent")

        def worker(_i: int):
            return self.store.submit_execution("jarvis-web", payload)

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(worker, range(8)))

        codes = [r[0] for r in results]
        exec_ids = {r[1]["execution_id"] for r in results}
        self.assertEqual(len(exec_ids), 1, "Concurrent identical submissions must yield exactly one execution_id")
        self.assertEqual(codes.count(202), 1)
        self.assertEqual(codes.count(200), 7)

        # Same idempotency key with modified prompt -> 409 IDEMPOTENCY_PAYLOAD_MISMATCH
        altered = dict(payload, prompt="Different prompt")
        with self.assertRaises(AdapterError) as ctx:
            self.store.submit_execution("jarvis-web", altered)
        self.assertEqual(ctx.exception.http_status, 409)
        self.assertEqual(ctx.exception.code, "IDEMPOTENCY_PAYLOAD_MISMATCH")

        # Same idempotency key scoped to a different service_id succeeds independently
        code_other, res_other = self.store.submit_execution("other-service", payload)
        self.assertEqual(code_other, 202)
        self.assertNotEqual(res_other["execution_id"], next(iter(exec_ids)))

    def test_cancellation_races_and_duplicate_stop_suppression(self) -> None:
        _, acc = self.store.submit_execution("jarvis-web", make_submission_payload("task_cancel_1"))
        eid1 = acc["execution_id"]
        self.store.dispatch_accepted_execution(eid1)
        self.store.apply_upstream_observation(eid1, {"state": "RUNNING"})

        # First cancel transitions to CANCELLING and issues 1 stop call
        c1, r1 = self.store.request_cancel(eid1, "stop 1")
        self.assertEqual(c1, 202)
        self.assertEqual(r1["state"], "CANCELLING")
        self.assertEqual(self.driver.stop_calls.count(eid1), 1)

        # Repeated cancel while CANCELLING returns 202 without duplicate stop call
        c2, r2 = self.store.request_cancel(eid1, "stop 2")
        self.assertEqual(c2, 202)
        self.assertEqual(r2["state"], "CANCELLING")
        self.assertEqual(self.driver.stop_calls.count(eid1), 1)

        # Race 1: Agent finishes (SUCCEEDED) before stop takes effect -> SUCCEEDED wins
        obs = self.store.apply_upstream_observation(eid1, {"state": "SUCCEEDED", "termination_reason": "AGENT_COMPLETED"})
        self.assertEqual(obs["state"], "SUCCEEDED")

        # Cancel against already terminal execution returns 200 with terminal state & snapshot_rev unchanged
        rev_before = obs["snapshot_rev"]
        c3, r3 = self.store.request_cancel(eid1, "late cancel")
        self.assertEqual(c3, 200)
        self.assertEqual(r3["state"], "SUCCEEDED")
        self.assertEqual(r3["snapshot_rev"], rev_before)
        self.assertTrue(r3["cancel_ignored_already_terminal"])
        self.assertEqual(self.driver.stop_calls.count(eid1), 1)

        # Race 2: Deadline exceeded followed by stop confirmation -> TIMED_OUT
        _, acc2 = self.store.submit_execution("jarvis-web", make_submission_payload("task_timeout"))
        eid2 = acc2["execution_id"]
        self.store.dispatch_accepted_execution(eid2)
        self.store.apply_upstream_observation(eid2, {"state": "CANCELLING", "deadline_exceeded": True})
        final2 = self.store.apply_upstream_observation(eid2, {"state": "CANCELLED"})
        self.assertEqual(final2["state"], "TIMED_OUT")
        self.assertEqual(final2["termination_reason"], "DEADLINE_EXCEEDED")

    def test_configuration_revocation_rejects_new_and_queued_work(self) -> None:
        # Queue task under rev_1 (auto_dispatch=False keeps it in ACCEPTED)
        _, acc = self.store.submit_execution("jarvis-web", make_submission_payload("task_revoked", config_rev="rev_1"))
        eid = acc["execution_id"]

        # Rotate active config to rev_2 removing hello-world
        self.store.put_repository_config("rev_2", [])

        # New submission against historical rev_1 is rejected
        with self.assertRaises(AdapterError) as ctx:
            self.store.submit_execution("jarvis-web", make_submission_payload("task_old_rev", config_rev="rev_1"))
        self.assertEqual(ctx.exception.code, "CONFIG_REVISION_NOT_ACTIVE")

        # Pre-dispatch revalidation fails queued task before calling upstream
        status = self.store.dispatch_accepted_execution(eid)
        self.assertEqual(status["state"], "FAILED")
        self.assertEqual(status["failure"]["code"], "CONFIG_AUTHORIZATION_REVOKED")
        self.assertNotIn(eid, self.driver.submit_calls)

    def test_snapshot_ordering_and_cursor_zero_gap_detection(self) -> None:
        _, acc = self.store.submit_execution("jarvis-web", make_submission_payload("task_order"))
        eid = acc["execution_id"]
        self.assertEqual((acc["state_seq"], acc["snapshot_rev"]), (1, 1))

        # Freshness/connectivity update without state change increments snapshot_rev only
        s2 = self.store.apply_upstream_observation(eid, {"connectivity": "UNREACHABLE"})
        self.assertEqual(s2["state"], "ACCEPTED")
        self.assertEqual((s2["state_seq"], s2["snapshot_rev"]), (1, 2))

        # State change increments both state_seq and snapshot_rev
        s3 = self.store.apply_upstream_observation(eid, {"state": "RUNNING", "connectivity": "REACHABLE"})
        self.assertEqual((s3["state_seq"], s3["snapshot_rev"]), (2, 3))

        # Append 3 events and evict seq < 3 -> cursor=0 MUST raise 410 EVENT_CURSOR_EXPIRED
        for i in range(1, 4):
            self.store.append_event(eid, "STEP", f"step {i}")
        self.store.evict_events_before(eid, 3)

        with self.assertRaises(AdapterError) as ctx:
            self.store.get_events(eid, cursor=0)
        self.assertEqual(ctx.exception.http_status, 410)
        self.assertEqual(ctx.exception.code, "EVENT_CURSOR_EXPIRED")
        self.assertEqual(ctx.exception.details["retained_from_seq"], 3)

        # Resuming at retained_from_seq - 1 succeeds
        page = self.store.get_events(eid, cursor=2)
        self.assertEqual([e["seq"] for e in page["events"]], [3])

    def test_http_hmac_auth_and_atomic_replay_protection(self) -> None:
        secret = b"test-secret-jarvis-web-k1-0000000000000000"
        now = 1764072600
        srv = ExecutionAdapterServer(
            ("127.0.0.1", 0),
            store=self.store,
            service_keys={"jarvis-web": {"k1": secret}},
            clock_fn=lambda: now,
        )
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            path = "/v1/capabilities"
            body_sha, sig = compute_hmac_signature(secret, "jarvis-web", "k1", "GET", path, str(now), "nonce-1", b"", "")
            headers = {
                "X-Service-Id": "jarvis-web",
                "X-Key-Id": "k1",
                "X-Timestamp": str(now),
                "X-Nonce": "nonce-1",
                "X-Body-SHA256": body_sha,
                "X-Signature": sig,
            }
            req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers, method="GET")
            with urllib.request.urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertFalse(data["production_dispatch_enabled"])

            # Replaying the exact same nonce -> 401 REPLAY_DETECTED
            req_replay = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers, method="GET")
            with self.assertRaises(urllib.error.HTTPError) as http_err:
                urllib.request.urlopen(req_replay)
            self.assertEqual(http_err.exception.code, 401)
            err_body = json.loads(http_err.exception.read().decode("utf-8"))
            self.assertEqual(err_body["error"]["code"], "REPLAY_DETECTED")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
