# EvalTwins

**Your AI eval went from 3/6 to 5/6. Which case got worse?** Pair two runs by case ID and trial, catch critical regressions and trace each decision to the original rows. Use a spreadsheet in the browser, a Python function in a test, or an exit code in CI.

[Paste a table](https://kx-36.github.io/evaltwins/?lang=en) · [中文说明](README.zh-CN.md) · [Download v0.1.0](https://github.com/kx-36/evaltwins/releases/tag/v0.1.0) · [MIT](LICENSE)

In the synthetic support example, the new router correctly handles three more requests but changes `A-04` from `abstain` to `reset`. The team permits one ordinary regression. A failure on this critical case still blocks the release. Click the fourth pair to see the two source lines.

[![EvalTwins shows a higher aggregate pass count and the critical A-04 regression](media/preview.png)](https://kx-36.github.io/evaltwins/?lang=en)

## Start with a spreadsheet

Open the [viewer](https://kx-36.github.io/evaltwins/?lang=en), choose **Paste table** and copy a range from Excel or Sheets, including the header. Try the sample below or [download the TSV](examples/comparison.tsv). You can also save the [standalone HTML](https://github.com/kx-36/evaltwins/releases/download/v0.1.0/evaltwins.html) and use it offline.

```tsv
case_id	before	after	critical	group
search	fail	pass	0	read
delete	pass	fail	1	write
notify	pass	pass	0	write
```

Use exactly these column names in this order. You can omit `group`, or both `critical` and `group`. For grades, enter `pass/fail`, `true/false`, `1/0`, `error`, `timeout`, `skipped` or `missing`. Empty grades count as missing. Use `true/false` or `1/0` for critical. This shortcut uses one trial per case and the default policy. It accepts plain tabs, no quoted or multiline cells, up to 5,000 rows and 2 MiB. Keep the original table to reproduce the result. Save report JSON to reopen it in the viewer.

## Install or run one file

Python 3.10+ with no third-party runtime dependencies. Download [evaltwins.pyz](https://github.com/kx-36/evaltwins/releases/download/v0.1.0/evaltwins.pyz) and run `python3 evaltwins.pyz demo --out review`. For the importable library and CLI, run the following in a virtual environment.

```sh
python3 -m pip install https://github.com/kx-36/evaltwins/releases/download/v0.1.0/evaltwins-0.1.0-py3-none-any.whl
evaltwins demo --out demo-report
```

The demo **intentionally exits 1** with `BLOCK`. Open `demo-report/index.html` locally. The same directory contains `report.json` for programs and `report.md` for a review. Every output directory must be new.

```sh
evaltwins init fixtures
evaltwins check fixtures/suite.csv fixtures/before.jsonl fixtures/after.jsonl \
  --max-regressions 1 --abstain abstain --out review-v2
```

This reproduces the critical block with raw labels omitted. To verify a pass, compare the known-good grades below or try the Python snippet. A local spreadsheet can be checked with `evaltwins table comparison.tsv --out sheet-report`. With the single file, replace `evaltwins` by `python3 evaltwins.pyz` in any command.

## Use your own results

Declare the cases independently of the run logs. An ID missing from both runs is visible only if the suite includes it. Keep the suite, grading rules, trial count and acceptance policy fixed when comparing systems.

**1. Define the suite.** A file named `suite.csv` could contain the following.

```csv
case_id,group,critical,revision
create,write,true,v3
lookup,read,false,v3
```

**2. Save the old and new grades.** These are two separate JSONL files with one object per line. Row order can differ.

`before.jsonl`

```jsonl
{"case_id":"lookup","revision":"v3","passed":false}
{"case_id":"create","revision":"v3","passed":true}
```

`after.jsonl`

```jsonl
{"case_id":"create","revision":"v3","passed":true,"cost_usd":"0.003","latency_ms":250}
{"case_id":"lookup","revision":"v3","passed":true,"cost_usd":"0.002","latency_ms":95}
```

**3. Check your release policy.** These inputs yield `PASS` with one win, no regressions, total cost $0.005 and p95 latency of 250 ms.

```sh
evaltwins check suite.csv before.jsonl after.jsonl \
  --min-pass-rate 1 --max-cost-usd 0.005 --max-p95-ms 250 \
  --before-name v1 --after-name v2 --out review
```

Add `--json` for the complete machine-readable report on stdout. Exit `0` means PASS, `1` a completed comparison with BLOCK, and `2` invalid input, options or output path. Preserve the exit code in CI.

### Input contract

All three files can independently be UTF-8 CSV, JSONL or NDJSON. A leading BOM is accepted. Each file is limited to 32 MiB. The suite can plan at most 50,000 pairs including trials. Duplicate keys, extra IDs, unknown columns, conflicting revisions and duplicate case/trial rows are errors. `metadata` is accepted and ignored.

| Field | Meaning |
| --- | --- |
| `case_id` | Required string on every row. `001` and `1` are different. |
| `group`, `critical` | Optional suite columns. Defaults are `ungrouped` and `false`. Use boolean values or the exact strings `true` / `false`. |
| `revision` | Optional string on every suite row. If set, the matching result on each side must carry the same value. |
| `expected`, `actual` | For classification, add `expected` to every suite row and provide `actual` for each successful observation. Exact, case-sensitive string equality determines the grade. |
| `passed` | For an existing grader, omit `expected` entirely and supply `passed` as a boolean for every successful observation. |
| `status` | Defaults to `ok`. For `timeout`, `error` or `skipped`, leave the grade and prediction absent or blank. These produce incomplete pairs. Missing rows are detected automatically. |
| `trial` | Set `--repeats N` for repeated trials. Each side must include trials `1` through `N` per case. With one trial, the field can be omitted. |
| `cost_usd`, `latency_ms` | Optional nonnegative decimals below 10¹² with at most nine fractional places. Use decimal strings for precise amounts. |

IDs, groups, revisions and classification labels are nonempty single-line strings up to 160 characters with no surrounding whitespace. Grade long text, retrieval output and tool arguments in your own evaluator, then pass its boolean decisions. Use the same grading logic on both sides.

### How a release is decided

- Each planned pair is one win, regression, both pass, both fail or incomplete. A win requires a prior failure and a candidate pass. A regression is the reverse.
- Any incomplete pair, critical candidate failure or candidate run with zero passes blocks. An already failing critical case still blocks. `--max-regressions N` permits up to N regressions, default zero. It cannot override those mandatory checks.
- `--min-pass-rate` compares candidate passes to **all planned pairs**. Optional `--max-cost-usd` caps total candidate cost and `--max-p95-ms` caps nearest-rank p95 latency. A cap requires full candidate metric coverage. Equality with a limit passes. The report displays coverage even without caps.
- `--abstain LABEL` counts false accepts and false refusals in classification mode. These counts are descriptive. Use critical cases or the regression limit to control blocking.

A PASS describes your supplied grades and rules. It makes no statistical significance claim. Trial numbers establish alignment only when your input generation actually pairs the trials. Repeated runs count as separate pairs.

## Python and real harnesses

```python
from evaltwins import Policy, compare

suite = [{"case_id": "lookup"}, {"case_id": "cancel", "critical": True}]
old = [{"case_id": "cancel", "passed": True}, {"case_id": "lookup", "passed": False}]
new = [{"case_id": item["case_id"], "passed": True} for item in suite]
report = compare(suite, old, new, policy=Policy(min_pass_rate=1))
assert report["decision"] == "PASS"
assert report["counts"]["win"] == 1
```

`compare` accepts paths or iterables of mappings. `compare_table(text)` runs the spreadsheet shortcut. `export(report, "fresh-dir")` writes the three artifacts. `InputError` indicates invalid data. File inputs retain original line numbers and SHA-256 digests. In-memory inputs use 1-based record numbers. Tables include the header when numbering lines.

- **RAG retrieval.** [A working grader](examples/retrieval.py) checks whether any relevant document appears in the first k results. Run `python3 -m examples.retrieval examples/retrieval.json --k 2 --out retrieval-review` from the checkout. The synthetic example improves from 2/4 to 3/4, yet the critical recovery document falls to rank three.
- **Streaming clients.** [SplitSSE](https://github.com/kx-36/splitsse#compare-a-repair-across-five-fixtures) runs five real byte-split sweeps against two decoders and writes files ready for `evaltwins check`.
- **Existing graders.** The [graded fixtures](examples/graded) include a passing repair and a run with a timeout and a missing case.

## Privacy and reproducibility

The core never sends model requests. The web app processes files in the page. Reports omit raw labels by default, but keep IDs, groups, names, verdicts, source positions, metrics and any tracked mistake categories. `--include-labels` adds predictions and answers to HTML and JSON. The built-in synthetic demo uses this option. Review all artifacts before sharing.

When you open an `evaltwins/v1` JSON file, the viewer recomputes totals, budget checks and the release decision from its rows and policy. It rejects inconsistent results, unknown fields and raw labels in a redacted report. If a file is rejected, the previous report stays visible and available for download.

This checks internal consistency only. Re-run the CLI on the original inputs to verify the data. File hashes identify the supplied bytes and do not verify their origin.

## Development

```sh
git clone https://github.com/kx-36/evaltwins.git
cd evaltwins
python3 -m unittest discover
python3 -m tools.build_demo --check
python3 -m tools.build_zipapp
python3 -m evaltwins check examples/graded/suite.jsonl examples/graded/before.csv examples/graded/after.csv
```

Run `python3 -m tools.build_demo` after changing the viewer. With Node installed, the tests compare the browser shortcut with Python across the full grid of supported grade tokens. The browser quick check uses only the fixed default rules. Use the Python API or CLI for multi-trial evaluations and budget limits.
