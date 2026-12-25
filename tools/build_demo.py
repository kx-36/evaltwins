"""Run with python -m tools.build_demo from the checkout."""

import argparse
from pathlib import Path

from evaltwins import compare
from evaltwins.cli import demo_report
from evaltwins.report import webpage

ROOT = Path(__file__).resolve().parents[1]
G = ROOT / "examples" / "graded"


def build():
    alternates = [
        compare(
            G / "suite.jsonl",
            G / "before.csv",
            G / file,
            suite_name=name,
            before_name="Agent v1",
            after_name="Agent v2",
        )
        for name, file in (("Incomplete run", "incomplete.jsonl"), ("Receipt fix", "after.csv"))
    ]
    return webpage(demo_report(), examples=alternates)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    out = ROOT / "docs" / "index.html"
    text = build().encode("utf-8")
    if p.parse_args().check:
        if not out.exists() or text != out.read_bytes():
            raise SystemExit("Run python -m tools.build_demo to refresh the viewer")
    else:
        out.write_bytes(text)
    print("Verified three deterministic reports")
