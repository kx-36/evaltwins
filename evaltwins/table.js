// Offline spreadsheet shortcut. This intentionally implements only one graded trial,
// no metrics and the default policy. tests/test_table.py checks parity with Python.
function compareTable(text, version, zh = false) {
  function error(en, cn, line) {
    throw new Error(
      (line ? (zh ? '第 ' + line + ' 行 · ' : 'Line ' + line + ' · ') : '') + (zh ? cn : en),
    );
  }
  if (new TextEncoder().encode(text).length > 2 * 1024 * 1024)
    error('Limit the table to 2 MiB.', '表格不能超过 2 MiB。');
  const lines = text
    .replace(/^\uFEFF/, '')
    .replace(/\r\n?/g, '\n')
    .replace(/\n+$/, '')
    .split('\n');
  const names = ['case_id', 'before', 'after', 'critical', 'group'];
  const head = lines.shift().split('\t');
  if (head.length < 3 || head.length > 5 || !head.every((name, i) => name === names[i]))
    error(
      'Start with case_id, before, after and optionally critical, group. Separate columns with tabs.',
      '第一行用制表符分隔 case_id、before、after，可依次追加 critical 和 group。',
    );
  if (!lines.length || lines.length > 5000)
    error('Include 1 to 5000 data rows.', '请提供 1 至 5000 行数据。');
  const yes = ['1', 'true'],
    no = ['0', 'false'];
  function validLabel(v, line) {
    if (!v || v !== v.trim() || [...v].length > 160 || /[\p{Cc}\p{Cs}\p{Cf}\p{Zl}\p{Zp}]/u.test(v))
      error(
        'Use a nonempty ID and group, at most 160 characters, without surrounding spaces.',
        '案例 ID 和分组需为 1 至 160 个字符，首尾不能有空格。',
        line,
      );
  }
  function grade(raw, line) {
    const token = raw.toLowerCase();
    let status = 'ok',
      passed = null;
    if ([...yes, 'pass'].includes(token)) passed = true;
    else if ([...no, 'fail'].includes(token)) passed = false;
    else if (['timeout', 'skipped', 'error', 'missing', ''].includes(token))
      status = token || 'missing';
    else
      error(
        'Expected pass, fail, true, false, 1, 0, timeout, skipped, error or missing.',
        '结果应填写 pass、fail、true、false、1、0、timeout、skipped、error 或 missing。',
        line,
      );
    return {
      line: status === 'missing' ? null : line,
      status,
      passed,
      cost_usd: null,
      latency_ms: null,
    };
  }
  const seen = new Set();
  const rows = lines.map((record, i) => {
    const line = i + 2;
    const cells = record.split('\t');
    if (cells.length !== head.length)
      error('Column count differs from the header.', '列数与表头不符。', line);
    const [case_id, old, next, flag = 'false', group = 'ungrouped'] = cells;
    validLabel(case_id, line);
    validLabel(group, line);
    if (seen.has(case_id)) error('Duplicate case ID.', '案例 ID 重复。', line);
    seen.add(case_id);
    if (![...yes, ...no].includes(flag.toLowerCase()))
      error('Set critical to 1, 0, true or false.', '关键标记请使用 1、0、true 或 false。', line);
    const before = grade(old, line),
      after = grade(next, line);
    const a = before.passed,
      b = after.passed;
    const change =
      a === null || b === null
        ? 'incomplete'
        : a === b
          ? a
            ? 'both_pass'
            : 'both_fail'
          : b
            ? 'win'
            : 'regression';
    return {
      case_id,
      trial: 1,
      group,
      critical: yes.includes(flag.toLowerCase()),
      suite_line: line,
      change,
      before,
      after,
    };
  });
  function aggregate(part) {
    const counts = {
      win: 0,
      regression: 0,
      both_pass: 0,
      both_fail: 0,
      incomplete: 0,
      planned: part.length,
      critical_failures: 0,
    };
    for (const row of part) {
      counts[row.change]++;
      if (row.critical && row.after.passed === false) counts.critical_failures++;
    }
    return counts;
  }
  function run(key, name) {
    const stats = {
      ok: 0,
      missing: 0,
      timeout: 0,
      error: 0,
      skipped: 0,
      name,
      passed: 0,
      failed: 0,
      cost_usd: null,
      cost_n: 0,
      p95_ms: null,
      latency_n: 0,
    };
    for (const row of rows) {
      const o = row[key];
      stats[o.status]++;
      if (o.status === 'ok') stats[o.passed ? 'passed' : 'failed']++;
    }
    return stats;
  }
  const grouped = new Map();
  for (const row of rows) {
    if (!grouped.has(row.group)) grouped.set(row.group, []);
    grouped.get(row.group).push(row);
  }
  const groups = Array.from(grouped, ([group, part]) => ({ group, ...aggregate(part) }));
  const counts = aggregate(rows),
    runs = { before: run('before', 'Before'), after: run('after', 'After') };
  const reasons = [];
  for (const [code, actual] of [
    ['incomplete', counts.incomplete],
    ['critical', counts.critical_failures],
    ['regressions', counts.regression],
  ])
    if (actual) reasons.push({ code, actual, limit: 0 });
  if (!runs.after.passed) reasons.push({ code: 'zero_passes', actual: 0, limit: 1 });
  return {
    schema: 'evaltwins/v1',
    version,
    decision: reasons.length ? 'BLOCK' : 'PASS',
    reasons,
    suite: { name: 'Table', mode: 'graded', cases: rows.length },
    policy: {
      repeats: 1,
      max_regressions: 0,
      min_pass_rate: null,
      max_cost_usd: null,
      max_p95_ms: null,
      track_abstention: false,
    },
    source_sha256: { suite: null, before: null, after: null },
    include_labels: false,
    source_format: 'table',
    counts,
    runs,
    groups,
    rows,
  };
}
