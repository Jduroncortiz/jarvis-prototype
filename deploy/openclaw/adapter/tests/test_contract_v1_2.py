import hashlib
import hmac
import json
import subprocess
import unittest
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


def assemble_signed_payload(inputs: dict) -> tuple[str, bytes]:
    body_bytes = inputs["body_utf8"].encode("utf-8")
    body_sha256 = hashlib.sha256(body_bytes).hexdigest()
    # Exact 8-field join with 7 LF (0x0a) separators; no rstrip() and no extra trailing newline.
    raw = (
        f"{inputs['service_id']}\n"
        f"{inputs['key_id']}\n"
        f"{inputs['method']}\n"
        f"{inputs['raw_path_and_query']}\n"
        f"{inputs['timestamp']}\n"
        f"{inputs['nonce']}\n"
        f"{body_sha256}\n"
        f"{inputs['telegram_user_id']}"
    ).encode("utf-8")
    return body_sha256, raw


class TestContractV12FixturesAndSigning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vectors_doc = json.loads((FIXTURES_DIR / "hmac_test_vectors.json").read_text(encoding="utf-8"))
        cls.contract_doc = json.loads((FIXTURES_DIR / "contract_v1_2_fixtures.json").read_text(encoding="utf-8"))

    def test_hmac_vectors_empty_and_populated_telegram_identity(self):
        vectors = {v["name"]: v for v in self.vectors_doc["vectors"]}
        self.assertIn("empty_telegram_id_with_query_and_empty_body", vectors)
        self.assertIn("populated_telegram_id_with_query_and_unicode_body", vectors)

        # Case 1: Empty X-Telegram-User-Id MUST retain the 7th 0x0a separator at the end
        v_empty = vectors["empty_telegram_id_with_query_and_empty_body"]
        body_sha, signed = assemble_signed_payload(v_empty["inputs"])
        self.assertEqual(body_sha, v_empty["expected"]["body_sha256"])
        self.assertEqual(signed.hex(), v_empty["expected"]["signed_hex"])
        self.assertEqual(signed.count(b"\n"), 7)
        self.assertTrue(signed.endswith(b"\n"), "7th separator before empty field 8 must be preserved")
        self.assertFalse(signed.endswith(b"\n\n"), "Must not append an extra trailing newline")

        # Verify rstrip() would corrupt the empty-telegram-id signature
        corrupted = signed.rstrip(b"\n")
        corrupted_sig = hmac.new(
            v_empty["inputs"]["secret_utf8"].encode("utf-8"), corrupted, hashlib.sha256
        ).hexdigest()
        self.assertNotEqual(corrupted_sig, v_empty["expected"]["signature_hex"])

        # Case 2: Populated X-Telegram-User-Id + query string + multi-byte Unicode body
        v_pop = vectors["populated_telegram_id_with_query_and_unicode_body"]
        body_sha_2, signed_2 = assemble_signed_payload(v_pop["inputs"])
        self.assertEqual(body_sha_2, v_pop["expected"]["body_sha256"])
        self.assertEqual(signed_2.hex(), v_pop["expected"]["signed_hex"])
        self.assertEqual(signed_2.count(b"\n"), 7)
        self.assertFalse(signed_2.endswith(b"\n"))

        # Independent cross-check against OpenSSL CLI for every vector
        for vec in self.vectors_doc["vectors"]:
            _, raw_bytes = assemble_signed_payload(vec["inputs"])
            ossl_sig = subprocess.run(
                ["openssl", "dgst", "-sha256", "-hmac", vec["inputs"]["secret_utf8"], "-hex"],
                input=raw_bytes,
                capture_output=True,
                check=True,
            ).stdout.decode("utf-8").strip().split()[-1]
            self.assertEqual(ossl_sig, vec["expected"]["signature_hex"], f"Failed OpenSSL check for {vec['name']}")

    def test_production_dispatch_disabled_and_capabilities_fail_closed(self):
        self.assertFalse(self.contract_doc["adapter_mode"]["production_dispatch_enabled"])
        caps = self.contract_doc["capabilities_response"]
        self.assertEqual(caps["contract_version"], "1.2")
        self.assertFalse(caps["production_dispatch_enabled"])
        for cap_name, meta in caps["upstream_support"].items():
            self.assertEqual(meta["source_confirmed"], "unverified", f"{cap_name} must remain unverified")
            self.assertFalse(meta["runtime_tested"], f"{cap_name} must not be marked runtime_tested")

    def test_cursor_zero_gap_detection_returns_410(self):
        err = self.contract_doc["events_cursor_zero_evicted_410"]["error"]
        self.assertEqual(err["code"], "EVENT_CURSOR_EXPIRED")
        self.assertEqual(err["details"]["requested_cursor"], 0)
        self.assertGreater(err["details"]["retained_from_seq"], 1)

    def test_terminal_cancellation_preserves_state_and_snapshot_rev(self):
        accepted = self.contract_doc["post_execution_accepted_202"]
        terminal = self.contract_doc["cancel_terminal_unchanged_200"]
        self.assertEqual(terminal["state"], "SUCCEEDED")
        self.assertTrue(terminal["cancel_ignored_already_terminal"])
        self.assertGreater(terminal["snapshot_rev"], accepted["snapshot_rev"])

    def test_result_separates_reported_from_observed_evidence(self):
        res = self.contract_doc["terminal_result_200"]
        self.assertIn("reported", res)
        self.assertIn("observed", res)
        self.assertNotIn("VERIFIED", json.dumps(res))
        test_obs = res["observed"]["test_observations"][0]
        self.assertEqual(test_obs["exit_code"], 0)
        self.assertEqual(test_obs["revision_sha"], res["observed"]["artifacts"]["head_commit_sha"])
        self.assertFalse(test_obs["code_changed_after_test"])


if __name__ == "__main__":
    unittest.main()
