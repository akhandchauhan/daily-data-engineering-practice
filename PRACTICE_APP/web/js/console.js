'use strict';
/* The console under the editor: editable testcases, Run, Submit and their results. */

const MAX_CASES = 8;
const cellSet = cells => new Set((cells || []).map(([r, c]) => r + ',' + c));
const clone = v => JSON.parse(JSON.stringify(v));

/* ---------- testcases ---------- */

const sampleCases = () => (work.problem.tests || []).filter(t => t.kind === 'sample' && t.data).map(t => clone(t.data)).slice(0, MAX_CASES);

function loadCases() {
  const saved = store.getJSON('cases:' + work.problem.id, null), sample = sampleCases();
  const fits = Array.isArray(saved) && saved.length && saved.every(c => schema.every(t =>
    Array.isArray(c[t.sql_name]) && c[t.sql_name].every(r => Array.isArray(r) && r.length === t.columns.length)));
  work.cases = fits ? saved : sample.length ? sample : [Object.fromEntries(schema.map(t => [t.sql_name, []]))];
  work.caseIndex = 0;
}
const casesChanged = () => JSON.stringify(work.cases) !== JSON.stringify(sampleCases());
function saveCases() {
  store.setJSON('cases:' + work.problem.id, casesChanged() ? work.cases : null);
  $('reset-cases').disabled = !casesChanged();
}

const isNumeric = type => /^(tiny|small|medium|big)?int|^(integer|decimal|numeric|float|double|real|bool|year)/i.test(type);
const isDate = type => /^(date|time)/i.test(type);

function parseCell(text, type) {
  const t = text.trim();
  if (isNumeric(type)) {
    if (t === '') return null;
    return /^-?(\d+\.?\d*|\.\d+)$/.test(t) && (/\./.test(t) || Number.isSafeInteger(+t)) ? +t : text;
  }
  return isDate(type) ? t || null : text;
}

function renderTestcase() {
  const panel = $('panel-testcase'), i = work.caseIndex, c = work.cases[i];
  const pick = n => { work.caseIndex = n; renderTestcase(); };
  const tabs = el('div', { class: 'case-tabs' },
    work.cases.map((_, n) => el('span', { class: 'case-tab' + (n === i ? ' on' : '') },
      el('button', { type: 'button', 'aria-pressed': String(n === i), on: { click: () => pick(n) } }, 'Case ' + (n + 1)),
      n === i && work.cases.length > 1 && iconButton('close', 'Delete case ' + (n + 1), () => { work.cases.splice(n, 1); pick(Math.max(0, n - 1)); saveCases(); }))),
    iconButton('plus', work.cases.length >= MAX_CASES ? 'You can have up to ' + MAX_CASES + ' cases' : 'Add a case (copies this one)',
      () => { work.cases.push(clone(c)); pick(work.cases.length - 1); saveCases(); }, { disabled: work.cases.length >= MAX_CASES }),
    el('span', { class: 'grow' }),
    el('button', { type: 'button', id: 'reset-cases', class: 'btn small quiet', icon: 'reset', disabled: !casesChanged(), title: 'Replace all cases with the sample',
      on: { click: async () => {
        const p = work.problem;
        if (!await ask({ title: 'Reset testcases', text: 'All your cases will be replaced with the sample.', ok: 'Reset', danger: true }) || work.problem !== p) return;
        store.set('cases:' + p.id, null);
        loadCases();
        renderTestcase();
      } } }, 'Reset to sample'));
  panel.replaceChildren(tabs, ...schema.map(t => gridBlock(t, c[t.sql_name])));
}

const tableName = t => work.lang === 'pandas' ? t.py_name : t.sql_name;

function gridBlock(t, rows) {
  const body = el('tbody'), empty = el('p', { class: 'table-note dim' }, 'No rows');
  const draw = () => {
    body.replaceChildren(...rows.map((row, r) => el('tr', null,
      row.map((_, c) => gridCell(row, c, t.columns[c], r)),
      el('td', { class: 'row-del' }, iconButton('trash', 'Delete row ' + (r + 1), () => { rows.splice(r, 1); draw(); saveCases(); })))));
    empty.hidden = rows.length > 0;
  };
  draw();
  return el('div', { class: 'block' }, el('h3', null, tableName(t)),
    el('div', { class: 'table-wrap grid-wrap' }, el('table', { class: 'grid' },
      el('thead', null, el('tr', null, t.columns.map(c => el('th', { scope: 'col' }, c.name, el('span', { class: 'type' }, shortType(c.type)))), el('th', { class: 'row-del' }))), body)),
    empty,
    el('button', { type: 'button', class: 'btn small quiet', icon: 'plus', on: { click: () => {
      rows.push(t.columns.map(() => null));
      draw();
      saveCases();
      body.lastChild.querySelector('input').focus();
    } } }, 'Add row'));
}
const shortType = type => String(type).toLowerCase().replace(/^enum\(.*$/, 'enum');

function gridCell(row, c, col, r) {
  const input = el('input', { type: 'text', spellcheck: 'false', autocomplete: 'off', 'aria-label': col.name + ', row ' + (r + 1) });
  const toggle = el('button', { type: 'button', class: 'null-toggle', tabindex: '-1' }, 'NULL');
  let last = row[c];
  const show = () => {
    const isNull = row[c] === null;
    if (isNull) input.value = '';
    input.placeholder = isNull ? 'NULL' : '';
    input.size = Math.max(8, input.value.length + 1);
    toggle.setAttribute('aria-pressed', String(isNull));
    toggle.title = isNull ? 'Give this cell a value' : 'Set this cell to NULL (Alt+N)';
    toggle.setAttribute('aria-label', toggle.title);
  };
  if (row[c] !== null) input.value = String(row[c]);
  const flip = () => {
    if (row[c] !== null) { last = row[c]; row[c] = null; }
    else {
      row[c] = last !== null && last !== undefined ? last : isNumeric(col.type) ? 0 : isDate(col.type) ? (/^time\b/i.test(col.type) ? '00:00:00' : '2020-01-01') : '';
      input.value = String(row[c]);
    }
    show();
    saveCases();
    input.focus();
  };
  input.addEventListener('input', () => { row[c] = parseCell(input.value, col.type); input.size = Math.max(8, input.value.length + 1);
    input.placeholder = row[c] === null ? 'NULL' : ''; toggle.setAttribute('aria-pressed', String(row[c] === null)); saveCases(); });
  input.addEventListener('keydown', e => { if (e.altKey && e.key.toLowerCase() === 'n') { e.preventDefault(); flip(); } });
  toggle.addEventListener('mousedown', e => e.preventDefault());
  toggle.addEventListener('click', flip);
  show();
  return el('td', { class: isNumeric(col.type) ? 'num' : '' }, el('div', { class: 'cell' }, input, toggle));
}

/* ---------- console visibility ---------- */

function showConsole(name) {
  for (const t of ['testcase', 'result']) {
    $('tab-' + t).setAttribute('aria-selected', String(t === name));
    $('panel-' + t).hidden = t !== name;
  }
}
function setConsoleOpen(on) {
  $('right-side').classList.toggle('console-closed', !on);
  $('toggle-console').setAttribute('aria-expanded', String(on));
  editor.refresh();
}

/* ---------- run and submit ---------- */

function updateButtons() {
  const ready = !!work.problem && (work.problem.languages || []).length > 0 && !work.busy;
  $('run').disabled = $('submit').disabled = !ready;
  $('run').querySelector('span').textContent = work.busy === 'run' ? 'Running…' : 'Run';
  $('submit').querySelector('span').textContent = work.busy === 'submit' ? 'Submitting…' : 'Submit';
}

async function execute(kind) {
  if (work.busy || !work.problem || $('run').disabled) return;
  const p = work.problem, lang = work.lang, results = work.results, code = editor.get();
  const cases = clone(work.cases), custom = casesChanged();
  work.busy = kind;
  results[lang] = { pending: kind };
  updateButtons();
  editor.clearError();
  setConsoleOpen(true);
  showConsole('result');
  renderResult();
  try {
    const body = { id: p.id, language: lang, code };
    if (kind === 'run' && custom) body.cases = cases;      // without cases the server runs the sample
    const reply = await api(kind, 'POST', body);
    results[lang] = { kind, reply, cases, selected: Math.max(0, (reply.results || []).findIndex(r => r.verdict !== 'Accepted')) };
    hideBanner();
  } catch (err) {
    results[lang] = { failure: err.message, down: err.status === 0 };
  }
  work.busy = null;
  updateButtons();
  if (work.problem === p && work.lang === lang) {
    renderResult();
    const reply = results[lang].reply, bad = reply && (reply.failed || (reply.results || [])[results[lang].selected]);
    if (bad && bad.line && editor.get() === code) editor.markError(bad.line);
  }
  if (kind === 'submit' && results[lang].reply) {
    try {
      await loadData();
      if (route.page === 'list') { renderList(); renderProgress(); }
      else if (work.problem) { renderStatus(); renderPosition(); }
    } catch (err) { report(err); }
    if (work.problem === p && leftTab() === 'submissions') renderSubmissions();
  }
}

/* ---------- results ---------- */

function renderResult() {
  const panel = $('panel-result'), r = work.results[work.lang];
  panel.scrollTop = 0;
  if (!r) return panel.replaceChildren(el('p', { class: 'dim' }, 'Run your code to see the result here.'));
  if (r.pending) return panel.replaceChildren(el('p', { class: 'dim pending' }, r.pending === 'run' ? 'Running your testcases…' : 'Running every test…'));
  if (r.failure) {
    return panel.replaceChildren(el('div', { class: 'verdict' }, el('strong', { class: 'bad' }, r.down ? 'Server not reachable' : 'Could not run')),
      el('pre', { class: 'message fail' }, r.failure));
  }
  panel.replaceChildren(...(r.kind === 'run' ? runView(r) : submitView(r.reply)).flat(2).filter(Boolean));
}

function runView(r) {
  const list = r.reply.results || [], test = list[r.selected], verdict = r.reply.verdict || (test && test.verdict) || 'No result';
  const time = list.reduce((sum, t) => sum + (t.runtime_ms || 0), 0);
  return [
    el('div', { class: 'verdict' }, el('strong', { class: verdict === 'Accepted' ? 'good' : 'bad' }, verdict), el('span', { class: 'dim' }, 'Runtime: ' + formatMs(time))),
    r.reply.message && !list.length ? el('pre', { class: 'message fail' }, String(r.reply.message)) : null,
    list.length > 0 && el('div', { class: 'case-tabs' }, list.map((t, n) => {
      const ok = t.verdict === 'Accepted';
      return el('span', { class: 'case-tab' + (n === r.selected ? ' on' : '') }, el('button', { type: 'button', 'aria-pressed': String(n === r.selected), 'aria-label': 'Case ' + (n + 1) + ', ' + t.verdict, on: { click: () => {
        r.selected = n;
        renderResult();
        $('panel-result').querySelectorAll('.case-tab button')[n].focus();
        if (t.line) editor.markError(t.line); else editor.clearError();
      } } }, el('span', { class: 'dot ' + (ok ? 'ok' : 'no') }), 'Case ' + (n + 1)));
    })),
    test && testView(test, test.input || r.cases[r.selected], verdict),
  ];
}

function submitView(s) {
  const link = s.submission_id !== undefined && s.submission_id !== null
    && el('button', { type: 'button', class: 'btn small', on: { click: () => openSubmission(s.submission_id) } }, 'View submission');
  const ok = s.verdict === 'Accepted', next = $('go-next').dataset.id;
  const head = el('div', { class: 'verdict' }, el('strong', { class: ok ? 'good' : 'bad' }, s.verdict),
    el('span', null, s.passed + ' / ' + s.total + ' testcases passed'),
    Number.isFinite(s.runtime_ms) ? el('span', { class: 'dim' }, 'Runtime: ' + formatMs(s.runtime_ms)) : null);
  if (ok) {
    return [head, el('div', { class: 'row' }, link, next && el('button', { type: 'button', class: 'btn small primary', on: { click: () => go('next') } }, 'Next problem'))];
  }
  const f = s.failed;
  return [head,
    el('div', { class: 'row' }, f && f.input && el('button', { type: 'button', class: 'btn small', icon: 'plus', on: { click: () => useAsTestcase(f.input) } }, 'Use as testcase'), link),
    s.message && !f ? el('pre', { class: 'message fail' }, String(s.message)) : null,
    f && f.name && el('p', { class: 'dim' }, 'Failing test: ' + f.name),
    f && testView(f, f.input, s.verdict)];
}

function useAsTestcase(input) {
  const wanted = Object.fromEntries(schema.map(t => [t.sql_name, clone(input[t.sql_name] || [])]));
  let at = work.cases.findIndex(c => JSON.stringify(schema.map(t => c[t.sql_name])) === JSON.stringify(schema.map(t => wanted[t.sql_name])));
  if (at < 0) {
    if (work.cases.length >= MAX_CASES) return toast('You already have ' + MAX_CASES + ' cases. Delete one first.');
    at = work.cases.push(wanted) - 1;
  }
  work.caseIndex = at;
  renderTestcase();
  saveCases();
  showConsole('testcase');
  toast('This is now case ' + (at + 1) + '.');
}

function testView(t, input, overall) {
  const ok = t.verdict === 'Accepted', parts = [];
  if (t.verdict !== overall) parts.push(el('p', { class: ok ? 'good' : 'bad' }, t.verdict));
  if (t.message) {
    parts.push(el('pre', { class: 'message' + (ok ? '' : ' fail') }, t.line && !String(t.message).startsWith('Line ' + t.line + '\n') ? el('strong', null, 'Line ' + t.line + '\n') : null, String(t.message)));
  }
  const a = t.actual, e = t.expected;
  if (t.stdout) parts.push(el('div', { class: 'block' }, el('h3', null, 'Stdout'), el('pre', { tabindex: '0' }, t.stdout)));
  if (a || e) {
    parts.push(el('div', { class: 'compare' },
      el('div', { class: 'block' }, el('h3', null, 'Output'), a ? dataTable(a.columns, a.rows, cellSet(t.diff_cells), a.total_rows) : el('p', { class: 'dim' }, 'No output')),
      el('div', { class: 'block' }, el('h3', null, 'Expected'), e ? dataTable(e.columns, e.rows, cellSet(t.expected_diff_cells), e.total_rows) : el('p', { class: 'dim' }, 'Not available for this case'))));
  }
  if (input) {
    parts.push(el('div', { class: 'inputs' }, schema.map(s => el('div', { class: 'block' }, el('h3', null, 'Input: ' + tableName(s)),
      dataTable(s.columns.map(c => c.name), input[s.sql_name] || [])))));
  }
  return parts;
}

/* `marks` holds the "row,col" cells to highlight; `total` is the real row count when the server cut the table. */
function dataTable(columns, rows, marks, total) {
  rows = rows || [];
  const cell = (v, r, c) => {
    const cls = (v === null || v === undefined || v === '' ? 'null' : typeof v === 'number' ? 'num' : '') + (marks && marks.has(r + ',' + c) ? ' differs' : '');
    return el('td', { class: cls, title: v === '' ? 'Empty string' : null }, v === null || v === undefined ? 'NULL' : v === '' ? "''" : String(v));
  };
  const note = total > rows.length ? 'Showing ' + rows.length + ' of ' + total + ' rows' : rows.length ? null : 'No rows';
  return el('div', null, el('div', { class: 'table-wrap', tabindex: '0' }, el('table', null,
    el('thead', null, el('tr', null, (columns || []).map(c => el('th', { scope: 'col' }, String(c))))),
    el('tbody', null, rows.map((row, r) => el('tr', null, row.map((v, c) => cell(v, r, c))))))),
  note && el('p', { class: 'table-note dim' }, note));
}
