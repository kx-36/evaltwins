"""Paired release checks on a predeclared set of case IDs."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .inputs import MISSING, InputError, Source, label, load_results, load_suite, number

VERSION = "0.1.0"
CHANGES = ("win", "regression", "both_pass", "both_fail", "incomplete")


@dataclass(frozen=True)
class Policy:
    repeats: int = 1
    max_regressions: int = 0
    min_pass_rate: Decimal | float | str | None = None
    max_cost_usd: Decimal | float | str | None = None
    max_p95_ms: Decimal | float | str | None = None
    abstain: str | None = None

    def __post_init__(self):
        if type(self.repeats) is not int or not 1 <= self.repeats <= 50_000:
            raise InputError("repeats must be in 1..50000")
        if type(self.max_regressions) is not int or not 0 <= self.max_regressions <= 50_000:
            raise InputError("max_regressions must be in 0..50000")
        for key in ("min_pass_rate", "max_cost_usd", "max_p95_ms"):
            val = getattr(self, key)
            if val is not None:
                object.__setattr__(self, key, number(val, key))
        if self.min_pass_rate is not None and self.min_pass_rate > 1:
            raise InputError("min_pass_rate must be in [0,1]")
        if self.abstain is not None:
            label(self.abstain, "abstain")


def _decimal(d):
    if d is None:
        return None
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _change(a, b):
    if a is None or b is None:
        return "incomplete"
    if a == b:
        return "both_pass" if a else "both_fail"
    return "win" if b else "regression"


def _observation(obs, case, policy, include):
    row = {
        "line": obs.line,
        "status": obs.status,
        "passed": obs.passed,
        "latency_ms": _decimal(obs.latency),
        "cost_usd": _decimal(obs.cost),
    }
    if include and case.expected is not None:
        row["actual"] = obs.actual
    if policy.abstain is not None and obs.status == "ok":
        if case.expected == policy.abstain and obs.actual != policy.abstain:
            row["mistake"] = "false_accept"
        if case.expected != policy.abstain and obs.actual == policy.abstain:
            row["mistake"] = "false_refusal"
    return row


def _run(rows, key, abstain, name):
    runs = [row[key] for row in rows]
    statuses = Counter(o["status"] for o in runs)
    prices = [Decimal(o["cost_usd"]) for o in runs if o["cost_usd"] is not None]
    timings = sorted(Decimal(o["latency_ms"]) for o in runs if o["latency_ms"] is not None)
    result = {k: statuses[k] for k in ("ok", "missing", "timeout", "error", "skipped")}
    result.update(
        name=name,
        passed=sum(o["passed"] is True for o in runs),
        failed=sum(o["passed"] is False for o in runs),
        cost_usd=_decimal(sum(prices, Decimal(0))) if prices else None,
        cost_n=len(prices),
        p95_ms=_decimal(timings[(95 * len(timings) - 1) // 100]) if timings else None,
        latency_n=len(timings),
    )
    if abstain is not None:
        result.update(
            false_accepts=sum(o.get("mistake") == "false_accept" for o in runs),
            false_refusals=sum(o.get("mistake") == "false_refusal" for o in runs),
        )
    return result


def _counts(rows):
    counts = Counter(row["change"] for row in rows)
    return {
        **{k: counts[k] for k in CHANGES},
        "planned": len(rows),
        "critical_failures": sum(
            row["critical"] and row["after"]["passed"] is False for row in rows
        ),
    }


def _reasons(policy, counts, after):
    required = counts["planned"]
    reasons = []

    def add(code, actual, limit):
        reasons.append({"code": code, "actual": actual, "limit": limit})

    if counts["incomplete"]:
        add("incomplete", counts["incomplete"], 0)
    if counts["critical_failures"]:
        add("critical", counts["critical_failures"], 0)
    if counts["regression"] > policy.max_regressions:
        add("regressions", counts["regression"], policy.max_regressions)
    if after["passed"] == 0:
        add("zero_passes", 0, 1)
    if policy.min_pass_rate is not None and after["passed"] < policy.min_pass_rate * required:
        add("pass_rate", f"{after['passed']}/{required}", _decimal(policy.min_pass_rate))
    for name, metric, cap in (
        ("cost", "cost_usd", policy.max_cost_usd),
        ("latency", "p95_ms", policy.max_p95_ms),
    ):
        if cap is None:
            continue
        n = after[name + "_n"]
        if n < required:
            add("missing_" + name, n, required)
        elif Decimal(after[metric]) > cap:
            add(metric, after[metric], _decimal(cap))
    return reasons


def _load(role, loader, *args):
    try:
        return loader(*args)
    except InputError as exc:
        raise InputError(f"{role}: {exc}") from exc


def compare(
    suite: Source,
    before: Source,
    after: Source,
    *,
    policy: Policy = Policy(),
    include_labels: bool = False,
    suite_name: str = "suite",
    before_name: str = "Before",
    after_name: str = "After",
) -> dict:
    """Compare files or iterables of mappings. In-memory inputs have 1-based record numbers."""
    if not isinstance(policy, Policy) or type(include_labels) is not bool:
        raise InputError("expected Policy and boolean include_labels")
    for title in (suite_name, before_name, after_name):
        label(title, "name", limit=100)
    cases, sh = _load("suite", load_suite, suite, policy.repeats)
    labels = next(iter(cases.values())).expected is not None
    if not labels and policy.abstain is not None:
        raise InputError("abstain requires an expected-label suite")
    a, ah = _load("before", load_results, before, cases, policy.repeats)
    b, bh = _load("after", load_results, after, cases, policy.repeats)
    rows = []
    groups = {}
    for case in cases.values():
        for trial in range(1, policy.repeats + 1):
            key = case.case_id, trial
            left, right = a.get(key, MISSING), b.get(key, MISSING)
            row = {
                "case_id": case.case_id,
                "trial": trial,
                "group": case.group,
                "critical": case.critical,
                "suite_line": case.line,
                "change": _change(left.passed, right.passed),
                "before": _observation(left, case, policy, include_labels),
                "after": _observation(right, case, policy, include_labels),
            }
            if include_labels and labels:
                row["expected"] = case.expected
            rows.append(row)
            groups.setdefault(case.group, []).append(row)
    counts = _counts(rows)
    with localcontext() as ctx:
        ctx.prec = 36
        runs = {
            "before": _run(rows, "before", policy.abstain, before_name),
            "after": _run(rows, "after", policy.abstain, after_name),
        }
        reasons = _reasons(policy, counts, runs["after"])
    return {
        "schema": "evaltwins/v1",
        "version": VERSION,
        "decision": "BLOCK" if reasons else "PASS",
        "reasons": reasons,
        "suite": {
            "name": suite_name,
            "mode": "labels" if labels else "graded",
            "cases": len(cases),
        },
        "policy": {
            "repeats": policy.repeats,
            "max_regressions": policy.max_regressions,
            "min_pass_rate": _decimal(policy.min_pass_rate),
            "max_cost_usd": _decimal(policy.max_cost_usd),
            "max_p95_ms": _decimal(policy.max_p95_ms),
            "track_abstention": policy.abstain is not None,
        },
        "source_sha256": {"suite": sh, "before": ah, "after": bh},
        "include_labels": bool(include_labels and labels),
        "counts": counts,
        "runs": runs,
        "groups": [{"group": k, **_counts(v)} for k, v in groups.items()],
        "rows": rows,
    }
