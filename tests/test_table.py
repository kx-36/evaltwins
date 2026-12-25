import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from itertools import product
from pathlib import Path

from evaltwins import InputError, __version__, compare_table
from evaltwins.cli import main

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "comparison.tsv"
HEADER = "case_id\tbefore\tafter\n"
MODES = ("PASS", "fail", "0", "1", "TRUE", "false", "missing", "", "error", "skipped", "timeout")
INVALID = [
    "",
    HEADER,
    HEADER + "x\ttrue\twrong",
    HEADER + "\tx\ttrue",
    HEADER + " leading space\tfalse\ttrue",
    HEADER + "x\t0\t1\nx\t0\t1",
    HEADER + "x\t0\t1\n\nx2\t1\t1",
    HEADER + "x\t0",
    HEADER + "x\t0\t1\ty",
    "case_id\tbefore\tafter\tcritical\nhello\t1\t1\tno",
    "case_id\tbefore\tafter\tcritical\tgroup\nhello\t1\t1\t1\t",
    "case_id\tbefore\tafter\tgroup\nx\t0\t1\tgroup",
]


class TableTests(unittest.TestCase):
    def test_grades_and_line_numbers_include_header(self):
        report = compare_table("\ufeff" + HEADER + "x\t\ttrue\r\ny\t0\t1\r\nz\tTRUE\t\r\n")
        self.assertEqual(report["counts"]["incomplete"], 2)
        self.assertEqual(report["counts"]["win"], 1)
        self.assertEqual(report["runs"]["after"]["passed"], 2)
        left, center, right = report["rows"]
        self.assertIsNone(left["before"]["line"])
        self.assertEqual(center["before"]["line"], 3)
        self.assertEqual(center["after"]["line"], 3)
        self.assertEqual(right["suite_line"], 4)
        self.assertIsNone(right["after"]["line"])
        self.assertEqual(compare_table(HEADER + "a\tfail\tpass")["decision"], "PASS")
        failed = compare_table(HEADER + "a\tfail\tfail")
        self.assertEqual(failed["reasons"][0]["code"], "zero_passes")

    def test_invalid_tables(self):
        for text in INVALID + [HEADER + "x" * (2**21), HEADER + "x\t1\t1\n" * 5001]:
            with self.subTest(length=len(text)), self.assertRaises(InputError):
                compare_table(text)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["table", str(SAMPLE), "--json", "--out", d + "/saved"]), 1)
            expected = compare_table(SAMPLE.read_text(encoding="utf-8"))
            self.assertEqual(json.loads(out.getvalue()), expected)
            self.assertEqual([e["code"] for e in expected["reasons"]], ["critical", "regressions"])
            bad = Path(d) / "broken.tsv"
            bad.write_bytes(b"\xff")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["table", str(bad)]), 2)

    @unittest.skipUnless(shutil.which("node"), "Node required only for the web parity check")
    def test_browser_and_python_agree(self):
        grid = ["case_id\tbefore\tafter\tcritical\tgroup"]
        inputs = [SAMPLE.read_text(encoding="utf-8"), "\ufeff" + HEADER + "你好\t1\t1\r\n"]
        for i, (a, b) in enumerate(product(MODES, repeat=2)):
            # Check every outcome in isolation as well as in an aggregate report.
            inputs.append(HEADER + f"test\t{a}\t{b}")
            grid.append(f"C-{i}\t{a}\t{b}\t{i % 2}\tgroup {i % 3}")
        inputs.append("\n".join(grid))
        script = (
            (ROOT / "evaltwins" / "table.js").read_text(encoding="utf-8")
            + """
const [version,inputs]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const result=inputs.map(text=>{try{return compareTable(text,version)}catch{return null}});
process.stdout.write(JSON.stringify(result));
"""
        )
        payload = json.dumps([__version__, inputs + INVALID]).encode()
        output = subprocess.run(
            ["node", "--input-type=commonjs", "-e", script],
            input=payload,
            capture_output=True,
            check=True,
            timeout=20,
        )
        self.assertEqual(
            json.loads(output.stdout), [compare_table(s) for s in inputs] + [None] * len(INVALID)
        )
