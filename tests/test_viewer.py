"""Exercise the same JSON import check used by both offline and hosted reports."""

import json
import shutil
import subprocess
import unittest
from copy import deepcopy
from pathlib import Path

from evaltwins import Policy, compare, compare_table
from evaltwins.cli import demo_report

PACKAGE = Path(__file__).resolve().parents[1] / "evaltwins"


def accepted(reports):
    script = "\n".join(
        (PACKAGE / name).read_text(encoding="utf-8") for name in ("table.js", "validate.js")
    )
    script += """
const reports = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(reports.map(r => {
    try { validateReport(r); return true; } catch { return false; }
})));
"""
    result = subprocess.run(
        ["node", "--input-type=commonjs", "-e", script],
        input=json.dumps(reports).encode(),
        capture_output=True,
        check=True,
        timeout=20,
    )
    return json.loads(result.stdout)


def repeated():
    suite = [{"case_id": "A", "expected": "yes", "critical": True}]
    saved = [
        {"case_id": "A", "trial": 1, "actual": "skip", "cost_usd": "999999999999.999999999"},
        {"case_id": "A", "trial": 2, "status": "timeout", "latency_ms": 20},
    ]
    return compare(
        suite,
        saved,
        saved,
        policy=Policy(repeats=2, abstain="skip", max_cost_usd=1, min_pass_rate=1, max_p95_ms=10),
        include_labels=True,
    )


def budget():
    # p95 is the 19th timing, only 10^-9 ms above the cap. The 20th is an outlier.
    suite = [{"case_id": str(i)} for i in range(20)]
    rows = [
        dict(row, passed=i != 0, latency_ms="99.000000001" if i < 19 else 100, cost_usd=0)
        for i, row in enumerate(suite)
    ]
    rows[0]["cost_usd"] = "999999999999"
    rows[-1]["cost_usd"] = "0.000000001"
    policy = Policy(min_pass_rate="0.950000001", max_cost_usd=999999999999, max_p95_ms=99)
    return compare(suite, rows, rows, policy=policy)


@unittest.skipUnless(shutil.which("node"), "Node required only for the web parity check")
class ViewerTests(unittest.TestCase):
    def test_python_reports_round_trip(self):
        valid = [
            demo_report(),
            compare_table("case_id\tbefore\tafter\n一\t0\t1\n二\tfail\tfail"),
            compare_table("case_id\tbefore\tafter\nX\t\tpass"),
            compare([{"case_id": "test", "expected": "ok"}], [], []),
            repeated(),
            budget(),
        ]
        self.assertEqual(
            [r["code"] for r in valid[-1]["reasons"]], ["pass_rate", "cost_usd", "p95_ms"]
        )
        self.assertEqual(accepted(valid), [True] * len(valid))

    def test_inconsistent_reports_and_extra_fields_are_rejected(self):
        demo = demo_report()
        hidden = compare_table("case_id\tbefore\tafter\nX\tpass\tpass")
        invalid = [dict(demo, decision="PASS", reasons=[]), dict(hidden, notes="private")]
        for original, path, value in (
            (demo, "counts.critical_failures", 0),
            (demo, "groups.0.planned", 99),
            (demo, "runs.after.cost_usd", "42"),
            (demo, "runs.before.false_accepts", 10),
            (demo, "rows.0.after.actual", "stale"),
            (demo, "rows.0.suite_line", 0),
            (demo, "policy.max_regressions", -1),
            (hidden, "rows.0.before.actual", "private"),
            (hidden, "rows.0.expected", "private"),
            (hidden, "runs.after.notes", "private"),
            (repeated(), "rows.1.case_id", "new case"),
            (repeated(), "rows.1.critical", False),
            (repeated(), "rows.1.trial", 1),
            (repeated(), "runs.after.timeout", 0),
            (budget(), "runs.after.p95_ms", "100"),
            (budget(), "reasons.0.limit", "0.95"),
        ):
            invalid.append(deepcopy(original))
            current = invalid[-1]
            *parts, key = path.split(".")
            for part in parts:
                current = current[int(part) if part.isdigit() else part]
            current[key] = value
        self.assertEqual(accepted(invalid), [False] * len(invalid))
