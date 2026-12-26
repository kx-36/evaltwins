import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from evaltwins.cli import demo_report
from tools.build_zipapp import build


class ArchiveTests(unittest.TestCase):
    def test_reproducible_build_keeps_samples_templates_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            app = folder / "evaltwins.pyz"
            build(app)
            original = app.read_bytes()
            build(app)
            self.assertEqual(app.read_bytes(), original)

            def run(*args):
                return subprocess.run(
                    [sys.executable, "-I", str(app), *args],
                    check=False,
                    cwd=folder,
                    capture_output=True,
                    timeout=20,
                )

            result = run("demo", "--json", "--out", "saved")
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(json.loads(result.stdout), demo_report())
            doc = (folder / "saved/index.html").read_text(encoding="utf-8")
            self.assertIn("function compareTable(", doc)
            self.assertNotIn("/*table*/", doc)
            self.assertIn("function validateReport(", doc)
            self.assertNotIn("/*validate*/", doc)
            self.assertEqual(run("init", "input").returncode, 0)
            self.assertEqual(run("init", "input").returncode, 2)
            self.assertEqual(
                run(
                    "check", "input/suite.csv", "input/before.jsonl", "input/after.jsonl"
                ).returncode,
                1,
            )
