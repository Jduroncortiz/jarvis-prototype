import concurrent.futures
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


class ImmediateTerminateDriver:
    def __init__(self) -> None:
        self.stop_calls: list[str] = []

    def submit_execution(self, execution: dict) -> dict:
        return {"state": "RUNNING", "upstream_ids": {"conversation_id": "conv_imm"}}

    def stop_execution(self, execution: dict) -> dict:
        self.stop_calls.append(execution["execution_id"])
        return {"terminated": True, "termination_reason": "CANCELLED_BY_USER"}


class RealDriverStub:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def submit_execution(self, execution: dict) -> dict:
        self.calls.append(execution["execution_id"])
        return {"state": "QUEUED", "upstream_ids": {"start_task_id": "real_1"}}

    def stop_execution(self, execution: dict) -> dict:
        return {"terminated": False}


class AmbiguousSubmitDriver:
    def submit_execution(self, execution: dict) -> dict:
        raise TimeoutError("upstream read timeout after sending POST")

    def stop_execution(self, execution: dict) -> dict:
        return {"terminated": False}


def payload_for(task_id: str, attempt: int = 1, config_rev: str = "rev_1") -> dict:
    return {
        "contract_version": "1.2",
        "idempotency_key": f"{task_id}:attempt:{attempt}",
        "jarvis_task_id": task_id,
        "attempt_number": attempt,
        "requested_by": {"jarvis_user_id": "usr_admin_01", "origin_interface": "web"},
        "target": {
            "project_alias": "hello-world",
            "repository": "Jduroncortiz/jarvis-hello-world",
            "base_branch": "main",
            "config_rev": config_rev,
        },
        "prompt": "Fix issue and run tests.",
        "constraints": {"max_runtime_seconds": 300},
    }


class TestContractV12Regressions(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmpdir.name) / "regressions.sqlite3")
        self.store = ExecutionStore(
            db_path=self.db_path,
            upstream=DisabledUpstreamDriver(),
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

    def test_1_immediate_termination_does_not_deadlock(self) -> None:
        drv = ImmediateTerminateDriver()
        s = ExecutionStore(
            db_path=self.db_path,
            upstream=drv,
            fixture_mode=True,
            production_dispatch_enabled=False,
            auto_dispatch=False,
        )
        try:
            _, acc = s.submit_execution("jarvis-web", payload_for("t_imm"))
            eid = acc["execution_id"]
            s.dispatch_accepted_execution(eid)

            done: dict = {}
            exc_holder: list[BaseException] = []

            def run_cancel() -> None:
                try:
                    done["res"] = s.request_cancel(eid, "immediate stop")
                except BaseException as exc:  # pragma: no cover
                    exc_holder.append(exc)

            th = threading.Thread(target=run_cancel, daemon=True)
            th.start()
            th.join(timeout=2.0)
            self.assertFalse(th.is_alive(), "request_cancel deadlocked on immediate confirmed termination")
            self.assertEqual(exc_holder, [])
            self.assertEqual(done["res"][0], 202)
            st = s.get_execution_status(eid)
            self.assertEqual(st["state"], "CANCELLED")
        finally:
            s.close()

    def test_2_real_driver_blocked_when_production_dispatch_disabled(self) -> None:
        real_drv = RealDriverStub()
        s = ExecutionStore(
            db_path=self.db_path,
            upstream=real_drv,
            fixture_mode=False,
            production_dispatch_enabled=False,
            auto_dispatch=False,
        )
        try:
            _, acc = s.submit_execution("jarvis-web", payload_for("t_prod_guard"))
            eid = acc["execution_id"]
            with self.assertRaises(AdapterError) as ctx:
                s.dispatch_accepted_execution(eid)
            self.assertEqual(ctx.exception.code, "PRODUCTION_DISPATCH_DISABLED")
            self.assertEqual(real_drv.calls, [])
        finally:
            s.close()

    def test_3_submission_exception_persists_uncertain_immediately_without_redispatch(self) -> None:
        s = ExecutionStore(
            db_path=self.db_path,
            upstream=AmbiguousSubmitDriver(),
            fixture_mode=True,
            production_dispatch_enabled=False,
            auto_dispatch=False,
        )
        try:
            _, acc = s.submit_execution("jarvis-web", payload_for("t_ambig"))
            eid = acc["execution_id"]
            st = s.dispatch_accepted_execution(eid)
            self.assertEqual(st["state"], "SUBMISSION_UNCERTAIN")
            self.assertTrue(st["failure"]["reconciliation_required"])
            # Calling dispatch again on SUBMISSION_UNCERTAIN must not redispatch
            st2 = s.dispatch_accepted_execution(eid)
            self.assertEqual(st2["state"], "SUBMISSION_UNCERTAIN")
        finally:
            s.close()

    def test_4_post_terminal_evidence_updates_snapshot_rev_without_changing_state(self) -> None:
        _, acc = self.store.submit_execution("jarvis-web", payload_for("t_post_ev"))
        eid = acc["execution_id"]
        self.store.dispatch_accepted_execution(eid)
        fin = self.store.apply_upstream_observation(eid, {"state": "SUCCEEDED"})
        self.assertEqual(fin["state"], "SUCCEEDED")
        seq_at_term = fin["state_seq"]
        rev_at_term = fin["snapshot_rev"]

        updated = self.store.record_terminal_evidence(
            eid,
            observed={
                "artifacts": {"head_commit_sha": "deadbeef" * 5, "commits_ahead": 1},
                "test_observations": [{"command": "pytest -q", "exit_code": 0, "revision_sha": "deadbeef" * 5, "worktree_dirty": False, "code_changed_after_test": False}],
            },
            signals={"quota_exhausted": True},
        )
        self.assertEqual(updated["state"], "SUCCEEDED")
        self.assertEqual(updated["state_seq"], seq_at_term)
        self.assertGreater(updated["snapshot_rev"], rev_at_term)
        res = self.store.get_execution_result(eid)
        self.assertEqual(res["observed"]["artifacts"]["commits_ahead"], 1)
        self.assertTrue(res["signals"]["quota_exhausted"])

    def test_5_event_high_water_mark_prevents_sequence_reuse_after_eviction(self) -> None:
        _, acc = self.store.submit_execution("jarvis-web", payload_for("t_hwm"))
        eid = acc["execution_id"]
        e1 = self.store.append_event(eid, "STEP", "one")
        e2 = self.store.append_event(eid, "STEP", "two")
        self.assertEqual((e1["seq"], e2["seq"]), (1, 2))

        self.store.evict_events_before(eid, 3)
        e3 = self.store.append_event(eid, "STEP", "three")
        self.assertGreaterEqual(e3["seq"], 3, "Eviction must not allow sequence reuse")

    def test_6_route_authorization_and_wrong_role_rejection_after_hmac(self) -> None:
        secret = b"test-secret-jarvis-web-k1-0000000000000000"
        now = 1764072600
        srv = ExecutionAdapterServer(
            ("127.0.0.1", 0),
            store=self.store,
            service_keys={
                "jarvis-web": {"k1": secret},
                "openclaw-telegram-bridge": {"k1": secret},
                "bad-role-svc": {"k1": secret},
            },
            service_roles={
                "jarvis-web": "jarvis-web",
                "openclaw-telegram-bridge": "telegram-bridge",
                "bad-role-svc": "unknown-role",
            },
            clock_fn=lambda: now,
        )
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            # Telegram bridge credential must be rejected (403) on adapter config/execution routes
            for idx, (svc, method, path, body) in enumerate([
                ("openclaw-telegram-bridge", "PUT", "/v1/config/repositories", b"{\"config_rev\":\"r\",\"projects\":[]}"),
                ("openclaw-telegram-bridge", "POST", "/v1/executions", b"{}"),
                ("bad-role-svc", "GET", "/v1/capabilities", b""),
            ], start=10):
                b_sha, sig = compute_hmac_signature(secret, svc, "k1", method, path, str(now), f"n-{idx}", body, "")
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}{path}",
                    data=body if method != "GET" else None,
                    method=method,
                    headers={
                        "X-Service-Id": svc,
                        "X-Key-Id": "k1",
                        "X-Timestamp": str(now),
                        "X-Nonce": f"n-{idx}",
                        "X-Body-SHA256": b_sha,
                        "X-Signature": sig,
                    },
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req)
                self.assertEqual(ctx.exception.code, 403)
                err = json.loads(ctx.exception.read().decode("utf-8"))
                self.assertEqual(err["error"]["code"], "FORBIDDEN")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_7_cross_store_instance_concurrency_and_cancel_recovery(self) -> None:
        store_a = ExecutionStore(db_path=self.db_path, upstream=DisabledUpstreamDriver(), fixture_mode=True, production_dispatch_enabled=False, auto_dispatch=False)
        store_b = ExecutionStore(db_path=self.db_path, upstream=DisabledUpstreamDriver(), fixture_mode=True, production_dispatch_enabled=False, auto_dispatch=False)
        try:
            p = payload_for("t_multi_store")
            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
                futs = [pool.submit((store_a if i % 2 == 0 else store_b).submit_execution, "jarvis-web", p) for i in range(6)]
                res = [f.result() for f in futs]

            eids = {r[1]["execution_id"] for r in res}
            self.assertEqual(len(eids), 1)
            eid = next(iter(eids))

            # Store A starts execution and enters CANCELLING without completing termination
            store_a.dispatch_accepted_execution(eid)
            store_a.apply_upstream_observation(eid, {"state": "RUNNING"})
            code_c, body_c = store_a.request_cancel(eid, "stop from store_a")
            self.assertEqual(code_c, 202)
            self.assertEqual(body_c["state"], "CANCELLING")

            # Separate Store B observes CANCELLING and confirms termination -> CANCELLED
            final = store_b.apply_upstream_observation(eid, {"state": "CANCELLED"})
            self.assertEqual(final["state"], "CANCELLED")
            self.assertEqual(store_a.get_execution_status(eid)["state"], "CANCELLED")
        finally:
            store_a.close()
            store_b.close()


if __name__ == "__main__":
    unittest.main()
