"""A strict, one-trial shortcut for columns copied from a spreadsheet."""

from __future__ import annotations

from .core import compare
from .inputs import InputError, label

HEADER = ["case_id", "before", "after", "critical", "group"]
TRUE = ("true", "1")
FALSE = ("false", "0")
LIMIT = 2 * 1024 * 1024


def _result(key, value):
    token = value.lower()
    if token in ("missing", ""):
        return None
    if token in ("timeout", "error", "skipped"):
        return {"case_id": key, "status": token}
    if token in (*TRUE, *FALSE, "pass", "fail"):
        return {"case_id": key, "passed": token in (*TRUE, "pass")}
    raise InputError("use pass, fail, true, false, 1, 0, timeout, skipped, error or missing")


def compare_table(text: str) -> dict:
    """Compare the pasted grades with the default policy. Line numbers include the header."""
    if not isinstance(text, str) or len(text.encode("utf-8", errors="replace")) > LIMIT:
        raise InputError("expected a UTF-8 table up to 2 MiB")
    lines = (
        text.removeprefix("\ufeff")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .rstrip("\n")
        .split("\n")
    )
    header = lines[0].split("\t")
    if not 3 <= len(header) <= 5 or header != HEADER[: len(header)]:
        raise InputError(
            "expected tab-separated case_id, before, after and optionally critical, group"
        )
    if not 1 <= len(lines) - 1 <= 5000:
        raise InputError("expected 1 to 5000 data rows")
    suite, before, after, seen = [], [], [], set()
    for line, data in enumerate(lines[1:], 2):
        cells = data.split("\t")
        try:
            if len(cells) != len(header):
                raise InputError("column count differs from the header")
            key, old, new = cells[:3]
            label(key, "case_id")
            if key in seen:
                raise InputError("duplicate case_id")
            seen.add(key)
            critical = cells[3].lower() if len(cells) > 3 else "false"
            if critical not in (*TRUE, *FALSE):
                raise InputError("critical must be true, false, 1 or 0")
            group = label(cells[4], "group") if len(cells) == 5 else "ungrouped"
            suite.append({"case_id": key, "critical": critical in TRUE, "group": group})
            for value, target in [(old, before), (new, after)]:
                row = _result(key, value)
                if row:
                    target.append(row)
        except InputError as exc:
            raise InputError(f"line {line}: {exc}") from exc

    report = compare(suite, before, after, suite_name="Table")
    report["source_format"] = "table"
    for line, row in enumerate(report["rows"], 2):
        row["suite_line"] = line
        for side in ("before", "after"):
            if row[side]["line"] is not None:
                row[side]["line"] = line
    return report
