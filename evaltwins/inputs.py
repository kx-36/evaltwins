"""Strict, line-aware input parsing. No raw prediction values in diagnostics."""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from os import PathLike
from pathlib import Path

MAX_ROWS = 50_000
MAX_BYTES = 32 * 1024 * 1024
Source = str | PathLike[str] | Iterable[Mapping[str, object]]


class InputError(ValueError):
    """A file or policy does not specify an unambiguous comparison."""


def label(value, name: str, *, limit: int = 160) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > limit
        or value != value.strip()
        or any(unicodedata.category(c) in {"Cc", "Cs", "Cf", "Zl", "Zp"} for c in value)
    ):
        raise InputError(
            f"{name} must be a nonempty, trimmed, single-line string up to {limit} characters"
        )
    return value


def number(value, name: str) -> Decimal:
    # Restrict size and scale so totals stay exact in the default decimal context.
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise InputError(f"invalid {name}")
    if isinstance(value, int) and not 0 <= value < 10**12:
        raise InputError(f"invalid {name}")
    text = str(value)
    if len(text) > 40 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]{1,3})?", text):
        raise InputError(f"invalid nonnegative {name}")
    result = Decimal(text)
    if result.as_tuple().exponent < -9 or result >= Decimal("1e12"):
        raise InputError(f"{name} must be below 10^12 with at most 9 decimal places")
    return result


def flag(value, name: str) -> bool:
    if isinstance(value, bool):
        return value
    if type(value) is str and value in ("true", "false"):
        return value == "true"
    raise InputError(f"{name} must be true or false")


def _object(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise InputError("duplicate JSON keys")
    return obj


def _invalid_number(_):
    raise InputError("non-finite JSON number")


def _jsonl(text):
    # Only a literal newline ends a JSON record; Unicode line separators can occur inside JSON.
    for line, s in enumerate(text.split("\n"), 1):
        if not s.strip():
            continue
        try:
            record = json.loads(
                s,
                object_pairs_hook=_object,
                parse_constant=_invalid_number,
                parse_float=Decimal,
            )
        except (ValueError, RecursionError, InvalidOperation) as exc:
            raise InputError(f"line {line}: invalid JSON or duplicate keys") from exc
        yield line, record


def _csv(text):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        names = next(reader, None)
        if not names or len(set(names)) != len(names) or not all(names):
            raise InputError("line 1: missing or duplicate CSV headers")
        while True:
            start = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                return
            if not row:
                continue
            if len(names) != len(row):
                raise InputError(f"line {start}: CSV field count does not match header")
            yield start, dict(zip(names, row))
    except csv.Error as exc:
        raise InputError(f"line {reader.line_num}: invalid CSV") from exc


def records(source: Source):
    """Return (line, row) pairs and, for files, a fingerprint of the original bytes."""
    if isinstance(source, (str, PathLike)):
        path = Path(source)
        ext = path.suffix.lower()
        if ext not in (".csv", ".jsonl", ".ndjson"):
            raise InputError("expected a .csv, .jsonl or .ndjson file")
        try:
            with path.open("rb") as f:
                raw = f.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise InputError("input exceeds 32 MiB")
            text = raw.decode("utf-8-sig")
        except (OSError, UnicodeError) as exc:
            raise InputError("cannot read input as UTF-8") from exc
        return (_csv(text) if ext == ".csv" else _jsonl(text)), sha256(raw).hexdigest()
    if isinstance(source, (Mapping, bytes)) or not isinstance(source, Iterable):
        raise InputError("expected a path or iterable of records")
    return enumerate(source, 1), None


@dataclass(frozen=True)
class Case:
    case_id: str
    expected: str | None
    group: str
    critical: bool
    revision: str | None
    line: int


@dataclass(frozen=True)
class Observation:
    status: str
    passed: bool | None
    actual: str | None
    cost: Decimal | None
    latency: Decimal | None
    line: int | None


MISSING = Observation("missing", None, None, None, None, None)
CASE_FIELDS = {"case_id", "expected", "group", "critical", "revision", "metadata"}
RESULT_FIELDS = {
    "case_id",
    "status",
    "actual",
    "passed",
    "cost_usd",
    "latency_ms",
    "trial",
    "revision",
    "metadata",
}


def _validate(row, fields):
    if not isinstance(row, Mapping):
        raise InputError("expected an object")
    if set(row) - fields:
        raise InputError("unknown column; valid columns are " + ", ".join(sorted(fields)))
    return label(row.get("case_id"), "case_id")


def _optional(row, key, parse):
    v = row.get(key)
    return None if v is None or v == "" else parse(v, key)


def load_suite(source: Source, repeats: int):
    rows, digest = records(source)
    cases = {}
    for line, row in rows:
        try:
            case_id = _validate(row, CASE_FIELDS)
            if case_id in cases:
                raise InputError(f"duplicate case_id, first at line {cases[case_id].line}")
            if (len(cases) + 1) * repeats > MAX_ROWS:
                raise InputError(f"maximum {MAX_ROWS} planned pairs")
            # Omitting the expected column selects pre-graded mode. Blank expectations
            # are a data error, even if every row in the file happens to be blank.
            expected = label(row["expected"], "expected") if "expected" in row else None
            revision = label(row["revision"], "revision") if "revision" in row else None
            group = label(row.get("group", "ungrouped"), "group")
            cases[case_id] = Case(
                case_id,
                expected,
                group,
                flag(row.get("critical", False), "critical"),
                revision,
                line,
            )
        except InputError as exc:
            raise InputError(f"line {line}: {exc}") from exc
    if not cases:
        raise InputError("empty suite")
    for name in ("expected", "revision"):
        if len({getattr(c, name) is None for c in cases.values()}) > 1:
            raise InputError(name + " must be present on every suite row or none")
    return cases, digest


def load_results(source: Source, cases: dict[str, Case], repeats: int):
    rows, digest = records(source)
    result = {}
    for line, row in rows:
        try:
            case_id = _validate(row, RESULT_FIELDS)
            if case_id not in cases:
                raise InputError("case_id is not in the suite")
            case = cases[case_id]
            if row.get("revision") != case.revision:
                raise InputError(f"revision mismatch with suite line {case.line}")
            t = row.get("trial", 1 if repeats == 1 else None)
            if not re.fullmatch(r"[1-9][0-9]{0,4}", str(t)) or int(t) > repeats:
                raise InputError(f"trial must be an integer from 1 through {repeats}")
            key = case_id, int(t)
            if key in result:
                raise InputError(f"duplicate case and trial, first at line {result[key].line}")
            status = row.get("status", "ok")
            if status not in ("ok", "error", "timeout", "skipped"):
                raise InputError("status must be ok, error, timeout or skipped")
            actual = _optional(row, "actual", label)
            passed = _optional(row, "passed", flag)
            if status != "ok":
                if actual is not None or passed is not None:
                    raise InputError("non-ok observations cannot carry a grade or prediction")
            elif case.expected is not None:
                if actual is None or passed is not None:
                    raise InputError("expected exactly one actual label")
                passed = actual == case.expected
            elif actual is not None or passed is None:
                raise InputError("expected exactly one passed boolean")
            cost = _optional(row, "cost_usd", number)
            latency = _optional(row, "latency_ms", number)
            result[key] = Observation(status, passed, actual, cost, latency, line)
        except InputError as exc:
            raise InputError(f"line {line}: {exc}") from exc
    return result, digest
