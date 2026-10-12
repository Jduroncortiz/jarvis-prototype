import importlib.util
import json
from pathlib import Path
import unittest

root = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("evaluate", root / "scripts/evaluate.py")
evaluation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluation)


class EvaluationTest(unittest.TestCase):
    def test_fixed_cases_and_separate_metrics_keep_errors_and_truncation(self):
        cases = json.loads((root / "evaluation/spanish-cases.json").read_text())["cases"]
        self.assertEqual(len(cases), 20)
        self.assertEqual(len({case["id"] for case in cases}), 20)
        groups = {case["group"] for case in cases}
        self.assertEqual(len(groups), 4)
        for group in groups:
            self.assertEqual(sum(case["group"] == group for case in cases), 5)
        result = evaluation.summarize([
            {"runtime_ttft_seconds": 1, "truncated": True},
            {"api_chat_seconds": 4}, {"error": "failed"},
        ])
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["truncated"], 1)
        self.assertEqual(result["runtime_ttft_seconds"]["n"], 1)
        self.assertEqual(result["api_chat_seconds"]["p95"], 4)
