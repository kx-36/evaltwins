(() => {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const pack = JSON.parse($('#payload').textContent);
  const demos = [pack.report, ...(pack.examples || [])];
  const sourceTag = pack.examples ? 'example' : 'saved';
  const chosen = new URLSearchParams(location.search).get('lang');
  let zh = chosen ? chosen === 'zh' : navigator.language.startsWith('zh');
  const t = (en, cn) => (zh ? cn : en);
  const textNodes = [...document.querySelectorAll('[data-zh]')].map((n) => [n, n.textContent]);
  const labels = [...document.querySelectorAll('[data-label]')].map((n) => [
    n,
    n.getAttribute('aria-label'),
  ]);
  const keys = ['regression', 'incomplete', 'win', 'both_fail', 'both_pass'];
  let report = demos[0],
    origin = sourceTag,
    demoIndex = 0,
    filter = 'all',
    group = null,
    current = [],
    page = 0,
    filtered = [],
    selected = null;
  const size = 20;
  const el = (tag, cls = '', value) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (value !== undefined) n.textContent = value;
    return n;
  };
  function names(k) {
    const map = {
      all: ['All', '全部'],
      regression: ['Regressed', '退步'],
      win: ['Improved', '改善'],
      both_pass: ['Both pass', '都通过'],
      both_fail: ['Both fail', '都失败'],
      incomplete: ['Incomplete', '未完成'],
      critical: ['Critical', '关键'],
      missing: ['Missing', '缺失'],
      error: ['Error', '异常'],
      timeout: ['Timeout', '超时'],
      skipped: ['Skipped', '跳过'],
      false_accept: ['False accept', '误接'],
      false_refusal: ['False refusal', '误拒'],
      before: ['Before', '旧版'],
      after: ['After', '新版'],
    };
    return t(...map[k]);
  }
  const status = (o) =>
    o.status !== 'ok' ? names(o.status) : o.passed ? t('Pass', '通过') : t('Fail', '失败');
  const tone = (o) => (o.status !== 'ok' ? 'gap' : o.passed ? 'ok' : 'bad');
  const mark = (o) => (o.status !== 'ok' ? '·' : o.passed ? '✓' : '×');
  function verdict(o) {
    const signal = el('span', 'signal ' + tone(o));
    const s = el('span', 'symbol', mark(o) + ' ');
    s.setAttribute('aria-hidden', 'true');
    signal.append(s, document.createTextNode(status(o)));
    return signal;
  }
  function explanation(reason) {
    const a = reason.actual,
      b = reason.limit;
    return {
      critical: t(
        'The candidate failed ' + a + ' critical ' + (a === 1 ? 'case.' : 'cases.'),
        '新版有 ' + a + ' 个关键案例未通过。',
      ),
      incomplete: t(
        a + ' pairs lack a grade on at least one side.',
        a + ' 对记录至少有一侧没有评分。',
      ),
      regressions: t(
        'Regressions exceeded the limit of ' + b + ' (' + a + ' found).',
        '退步 ' + a + ' 对，上限 ' + b + ' 对。',
      ),
      zero_passes: t('The candidate did not pass any case.', '新版没有任何案例通过。'),
      pass_rate: t('Pass rate ' + a + ' is below ' + b + '.', '通过率 ' + a + '，低于 ' + b + '。'),
      missing_latency: t(
        'Latency coverage is incomplete (' + a + '/' + b + ').',
        '延迟记录不全（' + a + '/' + b + '）。',
      ),
      missing_cost: t(
        'Cost coverage is incomplete (' + a + '/' + b + ').',
        '成本记录不全（' + a + '/' + b + '）。',
      ),
      p95_ms: t(
        'p95 latency ' + a + ' ms exceeds ' + b + ' ms.',
        'p95 延迟 ' + a + ' ms，超过 ' + b + ' ms。',
      ),
      cost_usd: t(
        'Total cost $' + a + ' exceeds $' + b + '.',
        '总费用 $' + a + '，超过 $' + b + '。',
      ),
    }[reason.code];
  }
  function summary() {
    const r = report,
      n = r.counts.planned,
      status = r.decision;
    $('#title').textContent =
      r.source_format === 'table' ? t('Table comparison', '表格对照') : r.suite.name;
    document.title = 'EvalTwins · ' + status + ' · ' + r.suite.name;
    $('#state').replaceChildren(
      el('span', 'verdict ' + status, status),
      el(
        'span',
        '',
        t(n + ' planned pairs', n + ' 对计划记录') +
          '  /  ' +
          t(r.suite.cases + ' cases', r.suite.cases + ' 个案例'),
      ),
    );
    $('#reasons').replaceChildren(
      ...(r.reasons.length
        ? r.reasons.map((x) => el('p', '', explanation(x)))
        : [
            el(
              'p',
              '',
              t('The recorded checks passed on this suite.', '这组案例满足报告中设定的规则。'),
            ),
          ]),
    );
    const tracks = $('#tracks');
    tracks.replaceChildren();
    for (const key of ['before', 'after']) {
      const o = r.runs[key],
        head = el('div', 'track-title'),
        line = el('div', 'track' + (n > 16 ? ' large' : ''));
      head.append(el('b', '', o.name), el('span', '', o.passed + ' / ' + n));
      if (n <= 16) {
        for (const row of r.rows) {
          const cell = el('button', 'tile ' + tone(row[key]), mark(row[key]));
          cell.title = row.case_id + ' #' + row.trial + ' · ' + statusText(row[key]);
          cell.type = 'button';
          cell.setAttribute('aria-label', o.name + ' · ' + cell.title);
          cell.dataset.idx = String(r.rows.indexOf(row));
          cell.addEventListener('click', () => {
            filter = 'all';
            group = null;
            $('#group').value = '';
            $('#search').value = '';
            selected = row;
            filterRows();
            if (matchMedia('(max-width:820px)').matches)
              $('#focus').scrollIntoView({ block: 'nearest' });
          });
          line.append(cell);
        }
      } else {
        for (const [name, v] of [
          ['ok', o.passed],
          ['bad', o.failed],
          ['gap', n - o.ok],
        ]) {
          if (!v) continue;
          const cell = el('span', 'tile ' + name);
          cell.style.flex = String(v);
          line.append(cell);
        }
      }
      if (n > 16) line.setAttribute('aria-hidden', 'true');
      tracks.append(head, line);
    }
    tracks.append(
      el(
        'div',
        'legend',
        n <= 16
          ? t(
              'Select a pair to inspect it.  ✓ pass   × fail   · ungraded',
              '点选一对结果。✓ 通过　× 失败　· 未评分',
            )
          : t(
              'Pass / planned. Segments show passes, failures and ungraded cases.',
              '通过数 / 计划数。分段依次为通过、失败和未评分。',
            ),
      ),
    );
    $('#preview').textContent = t('Allowed regressions ', '允许退步 ') + r.policy.max_regressions;
    const table = el('table'),
      h = el('tr'),
      header = el('thead'),
      body = el('tbody');
    const track = r.policy.track_abstention;
    const headings = [
      t('Run', '版本'),
      t('Passed', '通过'),
      t('Failed', '失败'),
      t('Ungraded', '未评分'),
      t('Known USD', '已知费用 USD'),
      t('p95 ms', 'p95 毫秒'),
    ];
    if (track) headings.push(names('false_accept'), names('false_refusal'));
    headings.forEach((s) => h.append(el('th', '', s)));
    header.append(h);
    for (const o of [r.runs.before, r.runs.after]) {
      const tr = el('tr');
      const vals = [
        o.name,
        o.passed,
        o.failed,
        n - o.ok,
        (o.cost_usd ?? '—') + ' (' + o.cost_n + '/' + n + ')',
        (o.p95_ms ?? '—') + ' (' + o.latency_n + '/' + n + ')',
      ];
      if (track) vals.push(o.false_accepts, o.false_refusals);
      vals.forEach((v) => tr.append(el('td', '', v)));
      body.append(tr);
    }
    table.append(header, body);
    $('#metrics').replaceChildren(table);
    const p = r.policy;
    $('#policy').textContent = [
      t('Trials per case ', '每题试验次数 ') + p.repeats,
      t('Max regressions ', '最多退步 ') + p.max_regressions,
      t('Min pass rate ', '最低通过率 ') + (p.min_pass_rate ?? '—'),
      t('Max cost USD ', '费用上限 USD ') + (p.max_cost_usd ?? '—'),
      t('Max p95 ms ', 'p95 上限 ms ') + (p.max_p95_ms ?? '—'),
    ].join('  /  ');
  }
  function statusText(o) {
    return status(o) + (o.mistake ? ' · ' + names(o.mistake) : '');
  }
  function inspect() {
    const row = selected,
      focus = $('#focus');
    focus.hidden = !row;
    focus.replaceChildren();
    for (const tile of document.querySelectorAll('button.tile')) {
      tile.setAttribute('aria-pressed', String(row === report.rows[Number(tile.dataset.idx)]));
    }
    if (!row) return;
    const title = el('h3', 'detail-title', row.case_id);
    if (row.critical) title.append(el('span', 'tag bad', names('critical')));
    focus.append(
      title,
      el(
        'p',
        '',
        row.group +
          ' / ' +
          t('Trial ', '第 ') +
          row.trial +
          (zh ? ' 次' : '') +
          ' / ' +
          t('Suite line ', '题集行 ') +
          row.suite_line,
      ),
    );
    if (report.include_labels)
      focus.append(el('div', 'expected', t('Expected ', '预期 ') + row.expected));
    for (const key of ['before', 'after']) {
      const x = row[key],
        label = el('div', 'run-title');
      label.append(el('b', '', report.runs[key].name), verdict(x));
      focus.append(el('hr'), label);
      if (report.include_labels && x.actual != null) focus.append(el('div', 'run-value', x.actual));
      if (x.mistake) focus.append(el('p', 'signal bad', names(x.mistake)));
      const notes = [
        x.line ? t('Line ' + x.line, '第 ' + x.line + ' 行') : t('No matching row', '没有对应记录'),
      ];
      if (x.latency_ms != null) notes.push(x.latency_ms + ' ms');
      if (x.cost_usd != null) notes.push('$' + x.cost_usd);
      focus.append(el('p', '', notes.join('  /  ')));
    }
    if (!report.include_labels) {
      focus.append(
        el('hr'),
        el(
          'p',
          '',
          t(
            'This report contains verdicts only. Use the line numbers to inspect the source files.',
            '报告只展示判定。请按行号核对输入文件。',
          ),
        ),
      );
    }
  }
  function selectRow(tr, row) {
    selected = row;
    $('#rows .active')?.classList.remove('active');
    $('#rows [aria-current]')?.removeAttribute('aria-current');
    tr.classList.add('active');
    tr.querySelector('button').setAttribute('aria-current', 'true');
    inspect();
    if (matchMedia('(max-width:820px)').matches) $('#focus').scrollIntoView({ block: 'nearest' });
  }
  function tableRows() {
    const part = filtered.slice(page * size, (page + 1) * size);
    if (!part.includes(selected)) selected = part[0] || null;
    const table = $('#rows');
    table.replaceChildren();
    for (const row of part) {
      const tr = el('tr', row === selected ? 'active' : '');
      const td = el('td'),
        button = el(
          'button',
          'case',
          row.case_id + (report.policy.repeats > 1 ? ' #' + row.trial : ''),
        );
      button.type = 'button';
      button.setAttribute('aria-controls', 'focus');
      if (row === selected) button.setAttribute('aria-current', 'true');
      td.append(
        button,
        el('span', 'sub', row.group + (row.critical ? ' · ' + names('critical') : '')),
      );
      tr.append(td);
      for (const key of ['before', 'after']) {
        const field = el('td');
        field.append(verdict(row[key]));
        tr.append(field);
      }
      const change = el('td');
      change.append(el('span', 'tag ' + row.change, names(row.change)));
      tr.append(change);
      tr.addEventListener('click', () => selectRow(tr, row));
      table.append(tr);
    }
    $('#empty').hidden = !!part.length;
    $('#pages').hidden = filtered.length <= size;
    $('#prev').disabled = page === 0;
    $('#next').disabled = (page + 1) * size >= filtered.length;
    $('#range').textContent =
      page * size + 1 + '–' + (page * size + part.length) + ' / ' + filtered.length;
    $('#total').textContent = filtered.length + ' / ' + report.rows.length;
    inspect();
  }
  function filterRows() {
    const term = $('#search').value.toLowerCase();
    const relevant = current.filter(
      (x) => (group === null || x.group === group) && x.case_id.toLowerCase().includes(term),
    );
    for (const button of $('#changes').children) {
      const k = button.dataset.key;
      button.setAttribute('aria-pressed', String(k === filter));
      button.querySelector('b').textContent =
        k === 'all' ? relevant.length : relevant.filter((r) => r.change === k).length;
    }
    filtered = relevant.filter((r) => filter === 'all' || r.change === filter);
    page = 0;
    tableRows();
  }
  function redraw(reset) {
    document.documentElement.lang = zh ? 'zh-CN' : 'en';
    $('#lang').textContent = zh ? 'EN' : '中文';
    textNodes.forEach(([node, en]) => {
      node.textContent = zh ? node.dataset.zh : en;
    });
    labels.forEach(([node, en]) => node.setAttribute('aria-label', zh ? node.dataset.label : en));
    $('#search').placeholder = t('Find case ID', '搜索案例 ID');
    $('#source').textContent =
      origin === 'example'
        ? t('Synthetic example', '合成示例')
        : origin === 'saved'
          ? t('Saved report', '本地报告')
          : origin === 'table'
            ? t('Pasted grades', '粘贴的评分')
            : t('Imported report', '导入的报告');
    const examples = $('#example');
    examples.hidden = demoIndex >= 0 && !pack.examples;
    examples.replaceChildren(
      ...demos.map(
        (item, i) =>
          new Option(
            i === 0 && !pack.examples ? t('Original report', '原始报告') : item.suite.name,
            String(i),
          ),
      ),
    );
    if (demoIndex < 0)
      examples.add(
        new Option(
          origin === 'table' ? t('Current table', '当前表格') : t('Local file', '本地文件'),
          '-1',
        ),
      );
    examples.value = String(demoIndex);
    if (reset) {
      $('#search').value = '';
      group = null;
      filter = 'all';
      selected = null;
      // Prioritize critical issues while keeping stable suite order within each category.
      const score = (r) => (r.critical && r.after.passed !== true ? -1 : keys.indexOf(r.change));

      current = [...report.rows].sort((a, b) => score(a) - score(b));
    }
    summary();
    const picker = $('#group');
    const gs = [...new Set(report.rows.map((r) => r.group))];
    picker.replaceChildren(
      new Option(t('All groups', '全部分组'), ''),
      ...gs.map((g) => new Option(g, g)),
    );
    picker.value = group ?? '';
    const options = $('#changes');
    options.replaceChildren();
    for (const k of ['all', 'regression', 'win', 'incomplete', 'both_fail', 'both_pass']) {
      if (k !== 'all' && report.counts[k] === 0) continue;
      const b = el('button', '', names(k));
      b.type = 'button';
      b.dataset.key = k;
      b.append(el('b'));
      b.addEventListener('click', () => {
        filter = k;
        selected = null;
        filterRows();
      });
      options.append(b);
    }
    $('#note').textContent =
      origin === 'table'
        ? t(
            'Computed here with the default rules. Keep the original TSV to reproduce the check.',
            '按默认规则在本机比较。请保留原始 TSV 以供复核。',
          )
        : t(
            'Recorded decision. Rerun the CLI on the original inputs to verify it.',
            '这里只展示报告中的判定。请用原始输入重新运行命令行工具核实。',
          );
    filterRows();
  }

  // Imported reports are untrusted data. Never interpret their text as markup or code.
  function validate(r) {
    const need = (v) => {
      if (!v) throw new Error('invalid');
    };
    const str = (x) => typeof x === 'string' && x.length > 0 && x.length <= 320;
    const num = (x) => x == null || (typeof x === 'string' && /^\d{1,20}(\.\d{1,9})?$/.test(x));
    need(
      r?.schema === 'evaltwins/v1' && ['PASS', 'BLOCK'].includes(r.decision) && str(r.suite.name),
    );
    need(
      Array.isArray(r.rows) &&
        r.rows.length > 0 &&
        r.rows.length <= 50000 &&
        r.rows.length === r.counts.planned,
    );
    need(
      Array.isArray(r.reasons) &&
        r.reasons.length <= 12 &&
        (r.decision === 'PASS') === (r.reasons.length === 0),
    );
    need(
      Number.isSafeInteger(r.suite.cases) &&
        Number.isSafeInteger(r.policy.repeats) &&
        r.suite.cases * r.policy.repeats === r.rows.length,
    );
    need([r.policy.min_pass_rate, r.policy.max_cost_usd, r.policy.max_p95_ms].every(num));
    need(Number.isSafeInteger(r.policy.max_regressions) && typeof r.include_labels === 'boolean');
    for (const reason of r.reasons) {
      need(
        [
          'critical',
          'incomplete',
          'regressions',
          'zero_passes',
          'pass_rate',
          'missing_latency',
          'missing_cost',
          'p95_ms',
          'cost_usd',
        ].includes(reason.code),
      );
      for (const k of ['actual', 'limit']) need(typeof reason[k] === 'number' || str(reason[k]));
    }
    const pairs = new Set();
    for (const row of r.rows) {
      need(
        str(row.case_id) &&
          str(row.group) &&
          typeof row.critical === 'boolean' &&
          keys.includes(row.change),
      );
      need(
        Number.isSafeInteger(row.suite_line) &&
          Number.isSafeInteger(row.trial) &&
          row.trial >= 1 &&
          row.trial <= r.policy.repeats,
      );
      if (r.include_labels) need(str(row.expected));
      const key = JSON.stringify([row.case_id, row.trial]);
      need(!pairs.has(key));
      pairs.add(key);
      for (const o of [row.before, row.after]) {
        need(['ok', 'error', 'timeout', 'missing', 'skipped'].includes(o.status));
        need(o.status === 'ok' ? typeof o.passed === 'boolean' : o.passed === null);
        need(o.status === 'missing' ? o.line === null : Number.isSafeInteger(o.line));
        need([undefined, 'false_accept', 'false_refusal'].includes(o.mistake));
        need(num(o.cost_usd) && num(o.latency_ms));
        if (o.actual != null) need(str(o.actual));
      }
      const a = row.before.passed,
        b = row.after.passed;
      need(
        row.change ===
          (a == null || b == null
            ? 'incomplete'
            : a === b
              ? a
                ? 'both_pass'
                : 'both_fail'
              : b
                ? 'win'
                : 'regression'),
      );
    }
    for (const change of keys)
      need(r.counts[change] === r.rows.filter((x) => x.change === change).length);
    for (const k of ['before', 'after']) {
      const run = r.runs[k];
      need(str(run.name) && num(run.cost_usd) && num(run.p95_ms));
      need(
        run.passed === r.rows.filter((x) => x[k].passed === true).length &&
          run.failed === r.rows.filter((x) => x[k].passed === false).length,
      );
      need(
        run.ok === run.passed + run.failed &&
          Number.isSafeInteger(run.cost_n) &&
          Number.isSafeInteger(run.latency_n),
      );
      if (r.policy.track_abstention)
        need(Number.isSafeInteger(run.false_accepts) && Number.isSafeInteger(run.false_refusals));
    }
  }
  function editor(open) {
    $('#sheet').hidden = !open;
    $('#paste').setAttribute('aria-expanded', String(open));
    $('#sheetError').hidden = true;
    if (open) $('#tsv').focus();
  }
  $('#paste').onclick = () => editor($('#sheet').hidden);
  $('#cancel').onclick = () => {
    editor(false);
    $('#paste').focus();
  };
  $('#fill').onclick = () => {
    if (
      $('#tsv').value.trim() &&
      !confirm(t('Replace the pasted rows with the sample?', '要用样例替换刚刚粘贴的内容吗？'))
    )
      return;
    $('#tsv').value =
      'case_id\tbefore\tafter\tcritical\tgroup\nsearch\tfail\tpass\t0\tread\ndelete\tpass\tfail\t1\twrite\nnotify\tpass\tpass\t0\twrite\n';
    $('#sheetError').hidden = true;
  };
  $('#compare').onclick = () => {
    let computed;
    try {
      computed = compareTable($('#tsv').value, pack.report.version, zh);
    } catch (error) {
      $('#sheetError').textContent = error.message;
      $('#sheetError').hidden = false;
      return;
    }
    report = computed;
    origin = 'table';
    demoIndex = -1;
    $('#error').hidden = true;
    editor(false);
    redraw(true);
    $('#title').focus();
  };
  $('#lang').onclick = () => {
    zh = !zh;
    redraw(false);
  };
  $('#open').onclick = () => $('#file').click();
  $('#search').oninput = filterRows;
  $('#group').onchange = (e) => {
    group = e.target.value || null;
    filterRows();
  };
  $('#prev').onclick = () => {
    page--;
    tableRows();
  };
  $('#next').onclick = () => {
    page++;
    tableRows();
  };
  $('#example').onchange = (e) => {
    demoIndex = Number(e.target.value);
    if (demoIndex < 0) return;
    origin = sourceTag;
    report = demos[demoIndex];
    $('#error').hidden = true;
    redraw(true);
  };
  $('#file').onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    e.target.value = '';
    try {
      if (file.size > 128 * 1024 * 1024) throw new Error('size');
      const imported = JSON.parse(await file.text());
      validate(imported);
      editor(false);
      report = imported;
      origin = 'imported';
      demoIndex = -1;
      $('#error').hidden = true;
      redraw(true);
    } catch {
      $('#error').textContent = t(
        'Could not read a valid EvalTwins report.json up to 128 MiB. The previous report is still shown.',
        '无法读取有效的 EvalTwins report.json（上限 128 MiB）。当前仍是上一份报告。',
      );
      $('#error').hidden = false;
    }
  };
  $('#download').onclick = () => {
    const link = el('a'),
      url = URL.createObjectURL(
        new Blob([JSON.stringify(report, null, 2) + '\n'], { type: 'application/json' }),
      );
    link.href = url;
    link.download = 'report.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  redraw(true);
})();
