"""Render the same decision for readers, programs, and an offline browser."""

from __future__ import annotations

import html
import json
import os
import re
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

from .inputs import InputError

REASONS = {
    "critical": "critical failures, maximum",
    "incomplete": "incomplete pairs, maximum",
    "regressions": "regressions, maximum",
    "zero_passes": "candidate passes, minimum",
    "pass_rate": "candidate pass rate, minimum",
    "missing_cost": "candidate cost observations, required",
    "missing_latency": "candidate latency observations, required",
    "p95_ms": "candidate p95 ms, maximum",
    "cost_usd": "candidate cost USD, maximum",
}


def _code(value):
    # Markdown punctuation and pipes must not turn a case ID into a link, mention or column.
    return (
        "<code>"
        + re.sub(
            r"[\x21-\x2c\x2f\x3a-\x40\x5b-\x60\x7b-\x7e]", lambda m: f"&#{ord(m[0])};", str(value)
        )
        + "</code>"
    )


def markdown(report: dict) -> str:
    counts = report["counts"]
    n = counts["planned"]
    lines = [
        f"## EvalTwins · {report['decision']}",
        "",
        f"{_code(report['suite']['name'])} · {n} planned pairs · {report['policy']['repeats']} trial(s) per case",
        "",
        "| Run | Pass / planned | Missing | Timeout | Error | Skipped | Known USD (n) | p95 ms (n) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for d in report["runs"].values():
        lines.append(
            f"| {_code(d['name'])} | {d['passed']}/{n} | {d['missing']} | {d['timeout']} | {d['error']} | {d['skipped']} | {d['cost_usd'] or '—'} ({d['cost_n']}) | {d['p95_ms'] or '—'} ({d['latency_n']}) |"
        )
    lines += [
        "",
        f"Wins {counts['win']} · regressions {counts['regression']} · both pass {counts['both_pass']} · both fail {counts['both_fail']} · incomplete {counts['incomplete']}.",
    ]
    if report["reasons"]:
        lines.extend(["", "| Blocking rule | Observed | Limit |", "| --- | ---: | ---: |"])
    for reason in report["reasons"]:
        name = REASONS[reason["code"]]
        lines.append(f"| {name[0].upper() + name[1:]} | {reason['actual']} | {reason['limit']} |")
    important = [
        r
        for r in report["rows"]
        if r["change"] in ("regression", "incomplete")
        or (r["critical"] and r["after"]["passed"] is False)
    ]
    if important:
        lines += [
            "",
            f"### Review ({len(important)} pairs, up to 40 shown)",
            "",
            "| Case | Trial | Change | Critical | Before | After | Lines (suite / before / after) |",
            "| --- | ---: | --- | --- | --- | --- | --- |",
        ]

        def verdict(o):
            return o.get("mistake") or (
                o["status"] if o["status"] != "ok" else ("pass" if o["passed"] else "fail")
            )

        for row in important[:40]:
            a, b = row["before"], row["after"]
            lines.append(
                f"| {_code(row['case_id'])} | {row['trial']} | {row['change']} | {'yes' if row['critical'] else 'no'} | {verdict(a)} | {verdict(b)} | {row['suite_line']} / {a['line'] or '—'} / {b['line'] or '—'} |"
            )
    return "\n".join(lines) + "\n"


def _safe_json(data):
    s = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    for char in "<>&\u2028\u2029":
        s = s.replace(char, f"\\u{ord(char):04x}")
    return s


def webpage(report: dict, *, examples=None) -> str:
    folder = files("evaltwins")
    source = folder.joinpath("view.html").read_text(encoding="utf-8")
    for name in ("table", "validate"):
        source = source.replace(
            f"/*{name}*/", folder.joinpath(f"{name}.js").read_text(encoding="utf-8")
        )
    for suffix in ("css", "js"):
        source = source.replace(
            "/*" + suffix + "*/", folder.joinpath("view." + suffix).read_text(encoding="utf-8")
        )
    source = source.replace("__VERDICT__", html.escape(report["decision"]))
    return source.replace("__PAYLOAD__", _safe_json({"report": report, "examples": examples}))


def write_folder(path, outputs):
    """Refuse existing paths. Only publish a complete set of files."""
    dest = Path(path)
    if dest.exists() or dest.is_symlink():
        raise InputError("output already exists; select a new directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent, prefix=".evaltwins-") as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir()
        for filename, contents in outputs:
            (folder / filename).write_bytes(contents.encode("utf-8"))
        # mkdir acts as a no-clobber lock for overlapping writers; POSIX rename
        # replaces an empty directory, so use files instead on Windows.
        dest.mkdir()
        try:
            if os.name == "nt":
                for item in folder.iterdir():
                    item.rename(dest / item.name)
            else:
                folder.rename(dest)
        except OSError:
            if not any(dest.iterdir()):
                dest.rmdir()
            raise
    return dest


def export(report: dict, path: str | Path) -> Path:
    """Write index.html, report.json and report.md in a new directory."""

    def artifacts():
        yield (
            "report.json",
            json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        )
        yield "report.md", markdown(report)
        yield "index.html", webpage(report)

    return write_folder(path, artifacts())
