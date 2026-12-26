# EvalTwins

**AI 评测从 3/6 提高到 5/6，哪一道题反而退步了？** 按案例 ID 和试验序号对齐两次结果，找出关键退步、缺失记录和超出预算的地方。可以在网页里粘贴表格，也可以用 Python 或命令行接入现有测试。

[在线比较](https://kx-36.github.io/evaltwins/?lang=zh) · [English](README.md) · [下载 v0.1.0](https://github.com/kx-36/evaltwins/releases/tag/v0.1.0) · [MIT](LICENSE)

合成的客服分流案例中，新版多答对了三道题，却把关键案例 `A-04` 从 `abstain` 改成了 `reset`。即使允许一处普通退步，这次发布仍会被拦下。点第四对色块可以查看新旧判定与来源行号。

[![EvalTwins 的总通过数提升，关键案例 A-04 却从通过变为失败](media/preview-zh.png)](https://kx-36.github.io/evaltwins/?lang=zh)

## 直接粘贴 Excel 表格

打开[网页](https://kx-36.github.io/evaltwins/?lang=zh)，选择「粘贴表格」，从 Excel 或在线表格里连表头一起复制。可以点击「填入样例」，也可以使用下方内容或[示例 TSV](examples/comparison.tsv)。下载[单文件网页](https://github.com/kx-36/evaltwins/releases/download/v0.1.0/evaltwins.html)后可离线使用。

```tsv
case_id	before	after	critical	group
search	fail	pass	0	read
delete	pass	fail	1	write
notify	pass	pass	0	write
```

依次填写案例 ID、旧版结果、新版结果、是否关键、分组。表头按示例填写，可以去掉最后一列或最后两列。结果支持 `pass/fail`、`true/false`、`1/0`、`error`、`timeout`、`skipped`，留空或填 `missing` 表示缺失。关键标记用 `true/false` 或 `1/0`。

此入口使用默认规则，每题一次。接受普通制表符分隔的单行单元格，不处理带引号的跨行字段，最多 5,000 行、2 MiB。保存报告 JSON 可以重新打开。需要复核时请保留原始表格。

## 安装或直接运行

Python 3.10 起可用，无第三方运行时依赖。可下载 [evaltwins.pyz](https://github.com/kx-36/evaltwins/releases/download/v0.1.0/evaltwins.pyz)，执行 `python3 evaltwins.pyz demo --out review`。需要导入 Python 库或使用 `evaltwins` 命令时，在虚拟环境中安装。

```sh
python3 -m pip install https://github.com/kx-36/evaltwins/releases/download/v0.1.0/evaltwins-0.1.0-py3-none-any.whl
evaltwins demo --out demo-report
```

示例会有意返回 `BLOCK` 和退出码 1。打开 `demo-report/index.html` 即可交互检查。同目录的 `report.json` 适合程序读取，`report.md` 适合代码评审。每次导出都要指定新的目录。

```sh
evaltwins init fixtures
evaltwins check fixtures/suite.csv fixtures/before.jsonl fixtures/after.jsonl \
  --max-regressions 1 --abstain abstain --out review-v2
```

上述命令同样能定位到关键退步，默认不写出原始预测和答案。表格文件可用 `evaltwins table comparison.tsv --out sheet-report`。使用单文件版本时，将命令开头的 `evaltwins` 换成 `python3 evaltwins.pyz`。

## 用自己的评测结果

先独立定义题集，再读取两次结果。这样即使某题在新旧两版中都消失了，也能被发现。对比时固定题集、评分规则、试验次数和验收条件。

**第一步，创建题集 `suite.csv`。**

```csv
case_id,group,critical,revision
create,write,true,v3
lookup,read,false,v3
```

**第二步，把旧版和新版结果分别存到两个文件。** 每行写一个 JSON 对象，行序可以不同。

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

**第三步，检查上线规则。** 这组输入应当通过，有一处改善、零退步，新版总费用为 0.005 美元，p95 延迟为 250 毫秒。

```sh
evaltwins check suite.csv before.jsonl after.jsonl \
  --min-pass-rate 1 --max-cost-usd 0.005 --max-p95-ms 250 \
  --before-name v1 --after-name v2 --out review
```

加 `--json` 可将完整报告打印到标准输出。退出码 `0` 表示通过，`1` 表示比较完成但被规则拦截，`2` 表示输入、参数或输出路径有问题。接入 CI 时保留该退出码。

### 字段说明

三个文件可以混用 UTF-8 CSV、JSONL 或 NDJSON，支持文件头 BOM。每个文件最多 32 MiB，题集乘以试验次数最多 50,000 对。重复键、题集外 ID、未知列、版本冲突、重复的案例和试验序号组合会报错。可选的 `metadata` 字段会被忽略。

| 字段 | 规则 |
| --- | --- |
| `case_id` | 每行必填字符串，`001` 和 `1` 是两个不同的 ID |
| `group`、`critical` | 题集可选列，默认 `ungrouped` 和 `false`。布尔值使用 true / false 或对应的小写字符串 |
| `revision` | 题目版本。若启用，所有题目及其结果都需填写对应版本 |
| `expected`、`actual` | 分类模式下，题集每行给出 `expected`，成功返回的结果给出 `actual`。以区分大小写的字符串完全相等为通过 |
| `passed` | 自带评分器时，题集完全省略 `expected`，每条成功返回的结果提供布尔评分 |
| `status` | 默认 `ok`。若为 `timeout`、`error` 或 `skipped`，评分和预测应留空或省略。没有对应行时自动标记为缺失 |
| `trial` | 通过 `--repeats N` 指定每题试验次数，每侧序号为 1 到 N。只有一次时可省略 |
| `cost_usd`、`latency_ms` | 可选的非负十进制数，小于 10¹²，最多九位小数。精确金额建议传十进制字符串 |

ID、分组、版本和分类标签必须是 1 到 160 个字符的单行字符串，首尾不能带空格。长文本、检索和工具参数可以用自己的评分器先判定，再传布尔结果。两侧需使用相同的评分逻辑。

### 哪些情况会拦截

- 每对记录归入改善、退步、均通过、均失败、未完成之一。改善指旧版失败且新版通过，退步则相反。
- 有未完成记录、新版关键失败或新版零通过时都会拦截。旧版也失败的关键案例仍然计入。`--max-regressions N` 允许最多 N 对退步，默认零，不能覆盖上述规则。
- `--min-pass-rate` 的分母是全部计划记录。`--max-cost-usd` 限制新版总费用，`--max-p95-ms` 限制按最近秩计算的新版 p95 延迟。设定上限后，相应指标必须完整。恰好等于上限时通过。
- 分类模式可用 `--abstain LABEL` 统计误接与误拒。计数本身不额外触发拦截。

通过只表示给定的评分满足指定条件。工具不作统计显著性推断。试验序号只有在两次运行确实按同一规则配对时才有对应含义。重复试验逐对计数。

## Python 接口与可运行示例

```python
from evaltwins import Policy, compare

suite = [{"case_id": "lookup"}, {"case_id": "cancel", "critical": True}]
old = [{"case_id": "cancel", "passed": True}, {"case_id": "lookup", "passed": False}]
new = [{"case_id": item["case_id"], "passed": True} for item in suite]
report = compare(suite, old, new, policy=Policy(min_pass_rate=1))
assert report["decision"] == "PASS"
assert report["counts"]["win"] == 1
```

`compare` 接受文件路径或字典序列。用 `compare_table(text)` 比较表格，用 `export(report, "fresh-dir")` 导出三种报告。无效数据会抛出 `InputError`。文件输入保留来源行号和 SHA-256 摘要，内存输入按从 1 开始的记录序号定位。表格行号包括表头。

- **RAG 检索。** [评分脚本](examples/retrieval.py)判断前 k 条结果是否至少命中一个相关文档。在源码目录执行 `python3 -m examples.retrieval examples/retrieval.json --k 2 --out retrieval-review`。示例总体从 2/4 提高到 3/4，但身份核验文档退到第三位。
- **流式输出。** [SplitSSE](https://github.com/kx-36/splitsse#compare-a-repair-across-five-fixtures) 对两种解码器各做五组真实字节切分测试，直接生成 `evaltwins check` 的三份输入。
- **已有评测器。** [布尔评分示例](examples/graded)同时提供通过样例和超时、缺行样例。

## 隐私与复核

核心不调用模型，网页在本机处理文件。报告默认省略原始标签，仍保留 ID、分组、名称、判定、来源位置、指标和启用的错误类型。`--include-labels` 会把原始预测和答案写入 HTML 与 JSON。内置演示使用合成数据并启用了该选项。对外分享前请检查报告内容。

导入 `evaltwins/v1` JSON 时，网页会根据明细和规则重新计算汇总、预算检查与发布判定。结果不一致、含未知字段，或标记为隐藏标签却带有原始标签的报告都会被拒绝。导入失败后，页面仍会显示上一份报告，下载的也是上一份。

这项检查只能确认报告内部一致。核实数据要用原始输入重新运行命令行。文件摘要能标识输入内容，无法证明输入来源。

## 从源码验证

```sh
git clone https://github.com/kx-36/evaltwins.git
cd evaltwins
python3 -m unittest discover
python3 -m tools.build_demo --check
python3 -m tools.build_zipapp
python3 -m evaltwins check examples/graded/suite.jsonl examples/graded/before.csv examples/graded/after.csv
```

修改网页后执行 `python3 -m tools.build_demo`。测试环境有 Node 时还会核对网页和 Python 对全部受支持评分组合的结果。多次试验和预算限制请使用 Python 接口或命令行。
