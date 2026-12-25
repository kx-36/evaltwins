import json
import tempfile
import unittest
from pathlib import Path

from evaltwins import InputError, Policy, compare

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "evaltwins" / "sample"
GRADES = ROOT / "examples" / "graded"
SUITE = [{"case_id": "a", "expected": "OK"}]
GOOD = [{"case_id": "a", "actual": "OK"}]
BAD = [{"case_id": "a", "actual": "wrong"}]


def demo(**opts):
    return compare(DEMO / "suite.csv", DEMO / "before.jsonl", DEMO / "after.jsonl", **opts)


class Comparison(unittest.TestCase):
    def test_gains_never_buy_a_critical_failure(self):
        r = demo(policy=Policy(max_regressions=1, abstain="abstain"))
        self.assertEqual(r["decision"], "BLOCK")
        self.assertEqual([item["code"] for item in r["reasons"]], ["critical"])
        a, b = r["runs"]["before"], r["runs"]["after"]
        self.assertEqual([a["passed"], b["passed"]], [3, 5])
        self.assertEqual(
            [r["counts"][k] for k in ("win", "regression", "both_pass", "both_fail", "incomplete")],
            [3, 1, 2, 0, 0],
        )
        self.assertEqual(
            [
                a["false_accepts"],
                a["false_refusals"],
                b["false_accepts"],
                b["false_refusals"],
            ],
            [1, 1, 1, 0],
        )
        row = r["rows"][3]
        self.assertEqual(row["case_id"], "A-04")
        self.assertEqual(
            (row["suite_line"], row["before"]["line"], row["after"]["line"]), (5, 4, 6)
        )
        self.assertNotIn("actual", row["after"])
        self.assertNotIn("expected", row)
        self.assertEqual(b["cost_usd"], "0.00203")
        self.assertEqual(b["p95_ms"], "125")
        self.assertNotIn("refund", json.dumps(r))

    def test_incomplete_pairs_never_win(self):
        r = compare(GRADES / "suite.jsonl", GRADES / "before.csv", GRADES / "incomplete.jsonl")
        self.assertEqual(r["counts"]["win"], 1)
        self.assertEqual(r["counts"]["incomplete"], 2)
        self.assertEqual(r["runs"]["after"]["timeout"], 1)
        self.assertEqual(r["runs"]["after"]["missing"], 1)
        self.assertEqual(r["decision"], "BLOCK")
        self.assertEqual(
            compare(GRADES / "suite.jsonl", GRADES / "before.csv", GRADES / "after.csv")[
                "decision"
            ],
            "PASS",
        )

    def test_invalid_data_not_silently_accepted(self):
        for rows in [
            GOOD * 2,
            [{"case_id": "other", "actual": "OK"}],
            [{"case_id": "a", "actual": "OK", "cost_usd": "NaN"}],
            [{"case_id": "a", "actual": "OK", "status": "timeout"}],
            [{"case_id": "a", "actual": "OK", "latency_ms": -0.1}],
            [{"case_id": "a", "passed": True}],
            [{"case_id": "a", "actual": "OK", "stats": {}}],
        ]:
            with self.subTest(rows=rows), self.assertRaises(InputError):
                compare(SUITE, GOOD, rows)
        for suite in [
            [],
            SUITE * 2,
            [dict(SUITE[0], critcal=True)],
            [dict(SUITE[0], critical="0")],
        ]:
            with self.assertRaises(InputError):
                compare(suite, GOOD, GOOD)

    def test_missing_metrics_do_not_pass_budget(self):
        r = compare(SUITE, GOOD, GOOD, policy=Policy(max_cost_usd="1", max_p95_ms=100))
        self.assertEqual({x["code"] for x in r["reasons"]}, {"missing_cost", "missing_latency"})
        self.assertEqual(r["decision"], "BLOCK")

    def test_planned_repeats_require_distinct_ids_and_full_coverage(self):
        a = [dict(GOOD[0], trial=1), dict(GOOD[0], trial=2)]
        p = Policy(repeats=2)
        self.assertEqual(compare(SUITE, a, a, policy=p)["decision"], "PASS")
        self.assertEqual(compare(SUITE, a, a[:1], policy=p)["decision"], "BLOCK")
        for after in (GOOD, a + a, [dict(a[0], trial=3)]):
            with self.assertRaises(InputError):
                compare(SUITE, a, after, policy=p)

    def test_csv_embedded_line_numbers_and_json_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            a.write_text('case_id,actual,metadata\nq,ok,"one\ntwo"\nr,ok,\n', encoding="utf-8")
            suite = [{"case_id": key, "expected": "ok"} for key in "qr"]
            self.assertEqual(compare(suite, a, a)["rows"][1]["after"]["line"], 4)
            b = Path(d) / "x.jsonl"
            b.write_text('{"case_id":"q","actual":"a","actual":"ok"}\n', encoding="utf-8")
            with self.assertRaisesRegex(InputError, "line 1"):
                compare(suite, a, b)
