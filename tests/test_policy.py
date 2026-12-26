import unittest

from evaltwins import InputError, Policy, compare
from tests.test_core import BAD, GOOD, SUITE, demo


class PolicyTests(unittest.TestCase):
    def test_previously_failed_critical_still_blocks(self):
        suite = [{"case_id": "a", "critical": True}, {"case_id": "b"}]
        rows = [{"case_id": "a", "passed": False}, {"case_id": "b", "passed": True}]
        r = compare(suite, rows, rows)
        self.assertEqual(r["counts"]["regression"], 0)
        self.assertEqual(r["reasons"], [{"code": "critical", "actual": 1, "limit": 0}])

    def test_incomplete_baseline_also_blocks_and_explicit_status_preserved(self):
        for status in ("timeout", "error", "skipped"):
            row = {"case_id": "a", "status": status, "cost_usd": "0.3", "latency_ms": 91}
            r = compare(SUITE, [row], GOOD)
            self.assertEqual(r["decision"], "BLOCK")
            self.assertEqual(r["counts"]["win"], 0)
            self.assertEqual(r["runs"]["before"]["cost_usd"], "0.3")
            self.assertEqual(r["runs"]["before"][status], 1)
        self.assertEqual(compare(SUITE, [], GOOD)["decision"], "BLOCK")

    def test_costs_decimal_and_nearest_rank(self):
        suite = [{"case_id": str(i)} for i in range(20)]
        rows = [
            {"case_id": str(i), "passed": True, "latency_ms": i + 1, "cost_usd": 0.1}
            for i in range(20)
        ]
        report = compare(
            suite, rows, rows, policy=Policy(max_cost_usd="2", max_p95_ms=19, min_pass_rate=1)
        )
        self.assertEqual(report["decision"], "PASS")
        self.assertEqual(report["runs"]["after"]["p95_ms"], "19")
        self.assertEqual(report["runs"]["after"]["cost_usd"], "2")
        over = compare(
            suite, rows, rows, policy=Policy(max_cost_usd="1.999999999", max_p95_ms="18.9")
        )
        self.assertEqual({r["code"] for r in over["reasons"]}, {"p95_ms", "cost_usd"})

    def test_revision_and_strict_typed_grades(self):
        suite = [{"case_id": "a", "revision": "r1"}]
        good = [{"case_id": "a", "revision": "r1", "passed": True}]
        for row in [
            dict(good[0], revision="r2"),
            {"case_id": "a", "passed": True},
            dict(good[0], passed=1),
            dict(good[0], passed="False"),
        ]:
            with self.assertRaises(InputError):
                compare(suite, good, [row])

    def test_policy_and_group_boundaries(self):
        for kwargs in (
            {"min_pass_rate": "1.0001"},
            {"max_regressions": -1},
            {"max_regressions": 50001},
            {"max_p95_ms": 10**5000},
            {"repeats": 0},
            {"max_cost_usd": "1e3.2"},
            {"max_p95_ms": float("nan")},
            {"repeats": True},
        ):
            with self.assertRaises(InputError):
                Policy(**kwargs)
        r = demo(policy=Policy(max_regressions=0, min_pass_rate="0.84"))
        self.assertEqual(
            {x["code"] for x in r["reasons"]}, {"pass_rate", "critical", "regressions"}
        )
        self.assertEqual(sum(g["planned"] for g in r["groups"]), 6)
        self.assertEqual(r["groups"][1]["critical_failures"], 1)
        self.assertEqual(compare(SUITE, BAD, BAD)["decision"], "BLOCK")

    def test_reordering_and_nonpublic_metadata(self):
        suite = [{"case_id": "001", "metadata": "do not print"}, {"case_id": "1"}]
        a = [{"case_id": "1", "passed": True}, {"case_id": "001", "passed": False}]
        r = compare(suite, a, a[::-1])
        self.assertEqual([o["case_id"] for o in r["rows"]], ["001", "1"])
        self.assertEqual(r["counts"]["both_fail"], 1)
        self.assertNotIn("do not print", str(r))
        self.assertFalse(r["include_labels"])

    def test_bad_label_and_wrong_metadata(self):
        for expected in ("", None, False, 1, " x", "\n", "x\0", "x" * 161):
            with self.assertRaises(InputError):
                compare([dict(SUITE[0], expected=expected)], GOOD, GOOD)
        with self.assertRaises(InputError):
            compare([{}], GOOD, GOOD)
        with self.assertRaises(InputError):
            compare(SUITE, GOOD, GOOD, include_labels=1)
