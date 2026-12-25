"""Command-line entry point. Exit 1 always means a completed, blocked comparison."""

from __future__ import annotations

import argparse
import json
import sys
from importlib.resources import files
from pathlib import Path

from .core import VERSION, Policy, compare
from .inputs import InputError
from .report import export, write_folder
from .table import LIMIT, compare_table

SAMPLES = ("suite.csv", "before.jsonl", "after.jsonl")


def sample_files():
    for name in SAMPLES:
        yield name, files("evaltwins").joinpath("sample").joinpath(name).read_text(encoding="utf-8")


def parser():
    p = argparse.ArgumentParser(prog="evaltwins", description="Paired AI evaluation release checks")
    p.add_argument("--version", action="version", version="%(prog)s " + VERSION)
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="copy the synthetic example to a new directory")
    init.add_argument("directory", type=Path)
    demo = sub.add_parser("demo", help="reproduce a deliberate critical regression (exit 1)")
    table = sub.add_parser("table", help="compare one spreadsheet of tab-separated grades")
    table.add_argument(
        "file", type=Path, help="UTF-8 .tsv with case_id, before, after[, critical[, group]]"
    )
    check = sub.add_parser("check", help="compare a fixed suite and two runs")
    for key in ("suite", "before", "after"):
        check.add_argument(key, type=Path)
        check.add_argument("--" + key + "-name", default=key.capitalize())
    check.add_argument(
        "--repeats", type=int, default=1, help="planned trials per case, numbered from 1"
    )
    check.add_argument("--max-regressions", type=int, default=0)
    check.add_argument(
        "--min-pass-rate", metavar="RATE", help="candidate passes / planned, in [0,1]"
    )
    check.add_argument(
        "--max-cost-usd", metavar="USD", help="total candidate cost, requires all rows"
    )
    check.add_argument(
        "--max-p95-ms", metavar="MS", help="nearest-rank candidate p95, requires all rows"
    )
    check.add_argument("--abstain", metavar="LABEL", help="track false accepts and false refusals")
    check.add_argument(
        "--include-labels",
        action="store_true",
        help="include raw expected and actual labels in HTML/JSON",
    )
    for cmd in (demo, check, table):
        cmd.add_argument("--out", type=Path, help="new directory for JSON, Markdown, offline HTML")
        cmd.add_argument("--json", action="store_true", help="print the entire JSON report")
    return p


def demo_report():
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as work:
        folder = write_folder(Path(work) / "sample", sample_files())
        return compare(
            *(folder / name for name in SAMPLES),
            policy=Policy(abstain="abstain", max_regressions=1),
            suite_name="Support triage",
            before_name="Router v1",
            after_name="Router v2",
            include_labels=True,
        )


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "init":
            write_folder(args.directory, sample_files())
            print("Created three synthetic fixtures in", args.directory)
            return 0
        if args.command == "demo":
            r = demo_report()
        elif args.command == "table":
            with args.file.open("rb") as f:
                raw = f.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise InputError("table exceeds 2 MiB")
            try:
                r = compare_table(raw.decode("utf-8"))
            except UnicodeError as exc:
                raise InputError("expected a UTF-8 table") from exc
        else:
            opts = {
                name: getattr(args, name)
                for name in (
                    "max_regressions",
                    "repeats",
                    "min_pass_rate",
                    "max_cost_usd",
                    "max_p95_ms",
                    "abstain",
                )
            }
            r = compare(
                args.suite,
                args.before,
                args.after,
                policy=Policy(**opts),
                include_labels=args.include_labels,
                suite_name=args.suite_name,
                before_name=args.before_name,
                after_name=args.after_name,
            )
        if args.out:
            export(r, args.out)
        if args.json:
            print(json.dumps(r, ensure_ascii=False, allow_nan=False))
        else:
            c = r["counts"]
            n = c["planned"]
            a, b = r["runs"]["before"]["passed"], r["runs"]["after"]["passed"]
            print(
                f"{r['decision']}  {a}/{n} -> {b}/{n} passed  |  wins={c['win']} regressions={c['regression']} incomplete={c['incomplete']}"
            )
            for reason in r["reasons"]:
                print(f"  {reason['code']}  observed {reason['actual']}  limit {reason['limit']}")
            if args.out:
                print("Report", args.out / "index.html")
        return 0 if r["decision"] == "PASS" else 1
    except (InputError, OSError) as exc:
        print(f"evaltwins: {exc}", file=sys.stderr)
        return 2
