// Validate before displaying or re-exporting any JSON. Reconstruct the decision from
// the rows and policy. Only the original inputs can establish whether the rows are true.
function validateReport(report) {
  const need = (condition) => {
    if (!condition) throw new Error('Invalid EvalTwins report');
  };
  const record = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
  function fields(value, required, optional = []) {
    need(record(value) && required.every((key) => Object.hasOwn(value, key)));
    need(Object.keys(value).every((key) => required.includes(key) || optional.includes(key)));
  }
  // Only recurse through the known summary shape, regardless of input nesting or key order.
  function match(value, expected) {
    if (!expected || typeof expected !== 'object') return need(value === expected);
    if (Array.isArray(expected)) {
      need(Array.isArray(value) && value.length === expected.length);
      expected.forEach((item, i) => match(value[i], item));
    } else {
      fields(value, Object.keys(expected));
      for (const key of Object.keys(expected)) match(value[key], expected[key]);
    }
  }
  const positive = (v) => Number.isSafeInteger(v) && v > 0;
  const number = (v) =>
    v === null || (typeof v === 'string' && /^(0|[1-9]\d{0,11})(?:\.\d{0,8}[1-9])?$/.test(v));

  fields(
    report,
    [
      'schema',
      'version',
      'decision',
      'reasons',
      'suite',
      'policy',
      'source_sha256',
      'include_labels',
      'counts',
      'groups',
      'runs',
      'rows',
    ],
    ['source_format'],
  );
  const { suite, policy, rows, runs, include_labels: labels } = report;
  need(report.schema === 'evaltwins/v1' && validText(report.version, 100));
  need(report.source_format === undefined || report.source_format === 'table');
  fields(suite, ['name', 'mode', 'cases']);
  need(validText(suite.name, 100) && ['graded', 'labels'].includes(suite.mode));
  need(typeof labels === 'boolean' && (!labels || suite.mode === 'labels'));
  fields(report.source_sha256, ['suite', 'before', 'after']);
  for (const hash of Object.values(report.source_sha256))
    need(hash === null || (typeof hash === 'string' && /^[0-9a-f]{64}$/.test(hash)));
  fields(policy, [
    'repeats',
    'max_regressions',
    'min_pass_rate',
    'max_cost_usd',
    'max_p95_ms',
    'track_abstention',
  ]);
  need(positive(suite.cases) && positive(policy.repeats));
  need(Array.isArray(rows) && rows.length <= 50000 && rows.length === suite.cases * policy.repeats);
  need(
    Number.isInteger(policy.max_regressions) &&
      policy.max_regressions >= 0 &&
      policy.max_regressions <= 50000,
  );
  need([policy.min_pass_rate, policy.max_cost_usd, policy.max_p95_ms].every(number));
  need(policy.min_pass_rate === null || units(policy.min_pass_rate) <= scale);
  need(
    typeof policy.track_abstention === 'boolean' &&
      (!policy.track_abstention || suite.mode === 'labels'),
  );
  fields(runs, ['before', 'after']);
  need(validText(runs.before.name, 100) && validText(runs.after.name, 100));

  const rowKeys = [
    'case_id',
    'trial',
    'group',
    'critical',
    'suite_line',
    'change',
    'before',
    'after',
  ];
  const obsKeys = ['line', 'status', 'passed', 'cost_usd', 'latency_ms'];
  if (labels) {
    rowKeys.push('expected');
    obsKeys.push('actual');
  }
  const cases = new Map();
  for (const row of rows) {
    fields(row, rowKeys);
    need(validText(row.case_id) && validText(row.group) && typeof row.critical === 'boolean');
    need(positive(row.suite_line) && positive(row.trial) && row.trial <= policy.repeats);
    if (labels) need(validText(row.expected));
    if (!cases.has(row.case_id)) cases.set(row.case_id, { first: row, trials: new Set() });
    const { first, trials } = cases.get(row.case_id);
    need(
      !trials.has(row.trial) &&
        first.group === row.group &&
        first.critical === row.critical &&
        first.suite_line === row.suite_line &&
        first.expected === row.expected,
    );
    trials.add(row.trial);
    for (const o of [row.before, row.after]) {
      fields(o, obsKeys, ['mistake']);
      need(['ok', 'timeout', 'error', 'skipped', 'missing'].includes(o.status));
      const ok = o.status === 'ok';
      need(ok ? typeof o.passed === 'boolean' : o.passed === null);
      need(number(o.cost_usd) && number(o.latency_ms));
      if (o.status === 'missing')
        need(o.line === null && o.cost_usd === null && o.latency_ms === null);
      else need(positive(o.line));
      if (o.mistake !== undefined)
        need(
          policy.track_abstention &&
            o.passed === false &&
            ['false_accept', 'false_refusal'].includes(o.mistake),
        );
      if (labels)
        need(
          ok ? validText(o.actual) && o.passed === (o.actual === row.expected) : o.actual === null,
        );
    }
    need(row.change === pairChange(row.before.passed, row.after.passed));
  }
  // Together with unique bounded trials and the planned row count, this ensures full coverage.
  need(cases.size === suite.cases);
  const derived = summarizeRows(rows, policy, runs.before.name, runs.after.name);
  for (const key of Object.keys(derived)) match(report[key], derived[key]);
}
