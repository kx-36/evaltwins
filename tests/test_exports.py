import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from evaltwins import InputError, compare, export, markdown
from evaltwins.cli import main
from tests.test_core import DEMO, GRADES, demo


class ExportTests(unittest.TestCase):
    def test_cli_codes_and_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(main(["init", str(path / "kit")]), 0)
                self.assertEqual(main(["init", str(path / "kit")]), 2)
                args = [
                    "check",
                    str(path / "kit/suite.csv"),
                    str(path / "kit/before.jsonl"),
                    str(path / "kit/after.jsonl"),
                    "--out",
                    str(path / "result"),
                ]
                self.assertEqual(main(args), 1)
                self.assertEqual(main(args), 2)
                self.assertEqual(
                    main(
                        [
                            "check",
                            str(GRADES / "suite.jsonl"),
                            str(GRADES / "before.csv"),
                            str(GRADES / "after.csv"),
                        ]
                    ),
                    0,
                )
            r = json.loads((path / "result/report.json").read_text(encoding="utf-8"))
            self.assertEqual(r["decision"], "BLOCK")
            self.assertEqual(r["source_sha256"]["before"], demo()["source_sha256"]["before"])
            self.assertIn("A-04", (path / "result/report.md").read_text(encoding="utf-8"))
            self.assertTrue((path / "result/index.html").is_file())

    def test_hostile_text_is_escaped_and_payload_round_trips(self):
        value = "</script><img src=x onerror=alert(1)>|[abc](https://example.invalid)"
        suite = [{"case_id": value, "expected": value}]
        results = [{"case_id": value, "actual": value}]
        r = compare(
            suite, results, results, include_labels=True, suite_name=value, before_name=value
        )
        self.assertNotIn("<img src", markdown(r))
        with tempfile.TemporaryDirectory() as d:
            doc = (export(r, Path(d) / "out") / "index.html").read_text(encoding="utf-8")
            self.assertNotIn(value, doc)
            embedded = doc.split('id="payload" type="application/json">')[1].split("</script>")[0]
            self.assertEqual(r, json.loads(embedded)["report"])
            self.assertNotIn("/*css*/", doc)
            self.assertNotIn("/*js*/", doc)

    def test_label_redaction_and_metrics(self):
        r = demo()
        with tempfile.TemporaryDirectory() as d:
            for f in export(r, Path(d) / "out").iterdir():
                data = f.read_text(encoding="utf-8")
                self.assertNotIn("invoice", data)
                self.assertNotIn(str(DEMO), data)
        with self.assertRaises(InputError):
            compare(DEMO / "suite.csv", DEMO / "before.jsonl", DEMO / "suite.csv")

    def test_invalid_files_include_role_and_line(self):
        cases = {
            "bad.csv": b"case_id,case_id\nx,y\n",
            "row.csv": b"case_id\nx,y\n",
            "val.jsonl": b'{"case_id":"a","actual":NaN}\n',
            "nested.jsonl": b'{"case_id":"a","actual":1e88888888888888888888888888}\n',
        }
        with tempfile.TemporaryDirectory() as d:
            for name, data in cases.items():
                f = Path(d) / name
                f.write_bytes(data)
                with self.subTest(file=name), self.assertRaisesRegex(InputError, r"after: line"):
                    compare([{"case_id": "a"}], [], f)
