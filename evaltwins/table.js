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
    if (!validText(v))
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
    const change = pairChange(before.passed, after.passed);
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
  const policy = {
    repeats: 1,
    max_regressions: 0,
    min_pass_rate: null,
    max_cost_usd: null,
    max_p95_ms: null,
    track_abstention: false,
  };
  return {
    schema: 'evaltwins/v1',
    version,
    suite: { name: 'Table', mode: 'graded', cases: rows.length },
    policy,
    source_sha256: { suite: null, before: null, after: null },
    include_labels: false,
    source_format: 'table',
    ...summarizeRows(rows, policy, 'Before', 'After'),
    rows,
  };
}

function validText(v, limit = 160) {
  return (
    typeof v === 'string' &&
    v.length > 0 &&
    v.length <= limit * 2 &&
    v === v.trim() &&
    [...v].length <= limit &&
    !/[\p{Cc}\p{Cs}\p{Cf}\p{Zl}\p{Zp}]/u.test(v)
  );
}

function pairChange(a, b) {
  if (a === null || b === null) return 'incomplete';
  if (a === b) return a ? 'both_pass' : 'both_fail';
  return b ? 'win' : 'regression';
}

// Match core.py exactly, including comparisons where a single 10^-9 changes the decision.
// Both pasted tables and imported reports go through this one set of rules.
const scale = 1000000000n;
function units(text) {
  const [whole, fraction = ''] = text.split('.');
  return BigInt(whole) * scale + BigInt(fraction.padEnd(9, '0'));
}
function decimalText(value) {
  const fraction = String(value % scale)
    .padStart(9, '0')
    .replace(/0+$/, '');
  return String(value / scale) + (fraction ? '.' + fraction : '');
}

function summarizeRows(rows, policy, beforeName, afterName) {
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
    let cost = 0n;
    const times = [];
    if (policy.track_abstention) {
      stats.false_accepts = 0;
      stats.false_refusals = 0;
    }
    for (const row of rows) {
      const o = row[key];
      stats[o.status]++;
      if (o.status === 'ok') stats[o.passed ? 'passed' : 'failed']++;
      if (o.mistake === 'false_accept') stats.false_accepts++;
      if (o.mistake === 'false_refusal') stats.false_refusals++;
      if (o.cost_usd !== null) {
        stats.cost_n++;
        cost += units(o.cost_usd);
      }
      if (o.latency_ms !== null) times.push(units(o.latency_ms));
    }
    if (stats.cost_n) stats.cost_usd = decimalText(cost);
    stats.latency_n = times.length;
    if (times.length) {
      times.sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
      stats.p95_ms = decimalText(times[Math.floor((95 * times.length - 1) / 100)]);
    }
    return stats;
  }
  const grouped = new Map();
  for (const row of rows) {
    if (!grouped.has(row.group)) grouped.set(row.group, []);
    grouped.get(row.group).push(row);
  }
  const groups = Array.from(grouped, ([group, part]) => ({ group, ...aggregate(part) }));
  const counts = aggregate(rows);
  const after = run('after', afterName);
  const runs = { before: run('before', beforeName), after };
  const required = rows.length;
  const reasons = [];
  const add = (code, actual, limit) => reasons.push({ code, actual, limit });
  if (counts.incomplete) add('incomplete', counts.incomplete, 0);
  if (counts.critical_failures) add('critical', counts.critical_failures, 0);
  if (counts.regression > policy.max_regressions)
    add('regressions', counts.regression, policy.max_regressions);
  if (!after.passed) add('zero_passes', 0, 1);
  if (
    policy.min_pass_rate !== null &&
    BigInt(after.passed) * scale < units(policy.min_pass_rate) * BigInt(required)
  )
    add('pass_rate', after.passed + '/' + required, policy.min_pass_rate);
  for (const [name, metric, cap] of [
    ['cost', 'cost_usd', policy.max_cost_usd],
    ['latency', 'p95_ms', policy.max_p95_ms],
  ]) {
    if (cap === null) continue;
    const n = after[name + '_n'];
    if (n < required) add('missing_' + name, n, required);
    else if (units(after[metric]) > units(cap)) add(metric, after[metric], cap);
  }
  return { decision: reasons.length ? 'BLOCK' : 'PASS', reasons, counts, groups, runs };
}
