"""Grade saved retrieval rankings without making a model request.

Run from the repository root with python -m examples.retrieval examples/retrieval.json.
The report uses 1-based record numbers within each array in the JSON file.
"""

import argparse
import json
import sys
from pathlib import Path

from evaltwins import InputError, compare, export, markdown


def document_ids(value, *, allow_empty):
    if not isinstance(value, list) or not all(isinstance(x, str) and x for x in value):
        raise InputError("document IDs must be a list of nonempty strings")
    if len(set(value)) != len(value) or (not value and not allow_empty):
        raise InputError("duplicate document IDs or empty relevance set")
    return value


def evaluate(data, k):
    """A query passes when the first k ranked document IDs include any relevant ID."""
    if type(k) is not int or k < 1:
        raise InputError("k must be a positive integer")
    relevant = {}
    suite = []
    for query in data["queries"]:
        key = query["case_id"]
        relevant[key] = set(document_ids(query["relevant"], allow_empty=False))
        suite.append({name: value for name, value in query.items() if name != "relevant"})

    def grade(rankings):
        for row in rankings:
            if row.get("status", "ok") != "ok":
                if "ranking" in row:
                    raise InputError("ungraded results must omit ranking")
                yield row
                continue
            key = row["case_id"]
            if key not in relevant or "passed" in row:
                raise InputError("unexpected query or supplied grade")
            ranking = document_ids(row["ranking"], allow_empty=True)
            result = {name: value for name, value in row.items() if name != "ranking"}
            result["passed"] = not relevant[key].isdisjoint(ranking[:k])
            yield result

    return compare(
        suite, grade(data["before"]), grade(data["after"]), suite_name=f"Retrieval hit@{k}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--k", type=int, default=2)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        report = evaluate(json.loads(args.input.read_text(encoding="utf-8-sig")), args.k)
        if args.out:
            export(report, args.out)
        print(markdown(report))
        return int(report["decision"] == "BLOCK")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Check the ranking file, k and output path ({type(exc).__name__}).", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
