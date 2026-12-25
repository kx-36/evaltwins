import json
import unittest
from pathlib import Path

from evaltwins import InputError
from examples.retrieval import evaluate


class RetrievalExampleTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "retrieval.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))

    def test_hit_at_k_is_query_level_and_matched_by_id(self):
        report = evaluate(self.data, 2)
        self.assertEqual(report["decision"], "BLOCK")
        self.assertEqual(report["runs"]["before"]["passed"], 2)
        self.assertEqual(report["runs"]["after"]["passed"], 3)
        self.assertEqual(report["counts"]["critical_failures"], 1)
        self.assertEqual(report["rows"][1]["after"]["line"], 2)
        self.assertNotIn("identity-check", str(report))
        self.assertEqual(evaluate(self.data, 3)["decision"], "PASS")

    def test_missing_query_and_duplicate_documents(self):
        self.data["after"].pop()
        self.assertEqual(evaluate(self.data, 3)["counts"]["incomplete"], 1)
        self.data["after"][0]["ranking"] = ["a", "a"]
        with self.assertRaises(InputError):
            evaluate(self.data, 3)
