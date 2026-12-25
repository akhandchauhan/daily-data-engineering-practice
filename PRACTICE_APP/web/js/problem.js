'use strict';
/* The problem page: opening a problem, the left tabs, navigation, drafts and the timer. */

const work = {
  problem: null, lang: 'sql', token: 0, busy: null,
  cases: [], caseIndex: 0,          // see console.js
  results: {},                      // language -> last result of this visit
};
const LEFT_TABS = ['description', 'solutions', 'submissions', 'notes'];
const listed = () => data.problems.find(p => p.id === (work.problem && work.problem.id)) || null;

/* ---------- opening ---------- */

async function openProblem(id) {
  if (work.problem && work.problem.id === id) { renderPosition(); return; }
  flushNotes();
  const token = ++work.token;
  let p;
  try {
    p = await api('problems/' + enc(id));
  } catch (err) {
    if (token !== work.token) return;
    if (err.status === 404) {
      toast('There is no problem "' + id + '".');
      location.hash = queryHash();
    } else showBanner(err.message, () => openProblem(id));
    return;
  }
  if (token !== work.token || route.page !== 'problem') return;
  hideBanner();
  work.problem = p;
  work.results = {};
  schema = p.tables || [];
  loadCases();
  document.title = problemLabel(p);
  renderDescription();
  showLeft('description');
  showConsole('testcase');
  renderPosition();
  const langs = p.languages || [], wanted = store.get('lang') || 'sql';
  setLang(langs.includes(wanted) ? wanted : langs[0] || 'sql', false);
  editor.refresh();
}

function renderPosition() {
  const list = filteredProblems(), at = list.findIndex(p => p.id === work.problem.id);
  const target = { prev: at > 0 ? list[at - 1] : null, next: at < 0 ? list[0] : list[at + 1] };
  for (const [dir, word] of [['prev', 'Previous'], ['next', 'Next']]) {
    const b = $('go-' + dir), p = target[dir];
    b.disabled = !p;
    b.title = p ? word + ': ' + problemLabel(p) : 'No ' + word.toLowerCase() + ' problem in this list';
    b.setAttribute('aria-label', b.title);
    b.dataset.id = p ? p.id : '';
  }
  $('position').textContent = at < 0 ? '' : at + 1 + ' / ' + list.length;
  $('to-list').href = queryHash();
}
function go(dir) {
  const id = $('go-' + dir).dataset.id;
  if (id) location.hash = '#/problem/' + enc(id);
}

function openDrawer() {
  const box = el('input', { type: 'search', placeholder: 'Search in this list', 'aria-label': 'Search in this list', autofocus: true });
  const rows = el('ul', { class: 'drawer-list' }), all = filteredProblems();
  const draw = () => {
    const words = box.value.toLowerCase().split(/\s+/).filter(Boolean);
    const shown = all.filter(p => words.every(w => problemLabel(p).toLowerCase().includes(w)));
    rows.replaceChildren(...(shown.length ? shown.map(p => el('li', null,
      el('a', { href: '#/problem/' + enc(p.id), 'aria-current': p.id === work.problem.id ? 'true' : null, on: { click: () => dialog.close('') } },
        statusMark(p.status), el('span', { class: 'name' }, problemLabel(p)), difficultyTag(p.difficulty)))) : [el('li', { class: 'dim empty' }, 'No match.')]));
  };
  box.addEventListener('input', draw);
  box.addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    e.preventDefault();
    const first = rows.querySelector('a');
    if (first) first.click();
  });
  const filtered = all.length !== data.problems.length;
  const dialog = openDialog(filtered ? 'Filtered problems (' + all.length + ')' : 'All problems (' + all.length + ')', [box, rows], null, 'drawer');
  draw();
  const current = rows.querySelector('[aria-current]');
  if (current) current.scrollIntoView({ block: 'center' });
}

/* ---------- left tabs ---------- */

function showLeft(name) {
  for (const t of LEFT_TABS) {
    $('tab-' + t).setAttribute('aria-selected', String(t === name));
    $('panel-' + t).hidden = t !== name;
  }
  if (name !== 'notes') flushNotes();
  if (name === 'description') return;
  ({ solutions: renderSolutions, submissions: renderSubmissions, notes: renderNotes })[name]();
}
const leftTab = () => LEFT_TABS.find(t => !$('panel-' + t).hidden);

/* Runs `load`, then `draw`, in a panel. Drops the reply if the user has moved on, and offers a retry on failure. */
async function fillPanel(name, load, draw) {
  const panel = $('panel-' + name), p = work.problem, run = {};
  panel.run = run;
  panel.replaceChildren(el('p', { class: 'dim' }, 'Loading…'));
  let nodes;
  try {
    nodes = draw(await load());
  } catch (err) {
    nodes = [el('p', { class: 'message fail' }, err.message), el('button', { type: 'button', class: 'btn', on: { click: () => fillPanel(name, load, draw) } }, 'Retry')];
  }
  if (work.problem === p && panel.run === run) panel.replaceChildren(...[nodes].flat(3).filter(Boolean));
}

function renderDescription() {
  const p = work.problem, info = listed(), body = $('panel-description'), review = p.needs_review || [];
  const tools = info && [starButton(info, () => {}), listsButton(info)];
  body.replaceChildren(
    el('div', { class: 'title-row' }, el('h1', null, problemLabel(p)), el('span', { id: 'solved-flag' })),
    el('div', { class: 'meta' }, difficultyTag(p.difficulty), el('span', { class: 'dim' }, pretty(p.topic)), el('span', { class: 'grow' }), tools));
  if (review.length) {
    body.append(el('details', { class: 'note' }, el('summary', null, 'The importer left open points, so the tests may be unreliable'),
      el('ul', null, review.map(r => el('li', null, String(r))))));
  }
  body.append(renderMarkdown(p.statement_md));
  body.scrollTop = 0;
  renderStatus();
}
function renderStatus() {
  const info = listed(), flag = $('solved-flag');
  if (flag) flag.replaceChildren(...(info && info.status ? [info.status === 'solved' ? 'Solved' : 'Attempted', statusMark(info.status)] : []));
}

function renderSolutions() {
  const p = work.problem;
  fillPanel('solutions', () => api('solutions/' + enc(p.id)), all => {
    const langs = [...LANGS].sort((a, b) => (b === work.lang) - (a === work.lang));
    const blocks = langs.flatMap(lang => (all[lang] || []).map(s => el('section', { class: 'solution' },
      el('div', { class: 'block-head' }, el('h3', null, LANG_NAME[lang] + (s.label ? ', ' + s.label : '')), copyToEditor(s.code, lang)),
      codeBlock(String(s.code), lang))));
    return blocks.length ? [el('p', { class: 'dim' }, 'Your own solutions from this repository.'), blocks] : el('p', { class: 'dim' }, 'You have no solution file for this problem.');
  });
}

function copyToEditor(code, lang) {
  return el('button', { type: 'button', class: 'btn small', icon: 'copy', on: { click: () => putInEditor(String(code), lang) } }, 'Copy to editor');
}
async function putInEditor(code, lang) {
  if (!(work.problem.languages || []).includes(lang)) return toast('This problem has no ' + LANG_NAME[lang] + ' editor.');
  const p = work.problem, draft = lang === work.lang ? editor.get() : store.get(draftKey(p.id, lang));
  if (draft === code && lang === work.lang) return toast('The editor already has this code.');
  if (draft !== null && draft.trim() && draft !== starter(p, lang) && draft !== code
    && !await ask({ title: 'Replace your code', text: 'Your current ' + LANG_NAME[lang] + ' code will be replaced.', ok: 'Replace' })) return;
  if (work.problem !== p) return;
  if (lang !== work.lang) setLang(lang);
  editor.replace(code);
  toast('Copied to the editor.');
}

function verdictText(s) { return el('span', { class: s.verdict === 'Accepted' ? 'good' : 'bad' }, s.verdict); }

function renderSubmissions() {
  const p = work.problem;
  fillPanel('submissions', () => api('submissions/' + enc(p.id)), list => {
    if (!list.length) return el('p', { class: 'dim' }, 'No submissions yet. Submit your code to see it here.');
    return el('table', { class: 'submissions' },
      el('thead', null, el('tr', null, ['Verdict', 'Language', 'Runtime', 'Submitted'].map(h => el('th', { scope: 'col' }, h)))),
      el('tbody', null, list.map(s => el('tr', { on: { click: () => openSubmission(submissionId(s)) } },
        el('td', null, el('button', { type: 'button', class: 'link ' + (s.verdict === 'Accepted' ? 'good' : 'bad') }, s.verdict)),
        el('td', null, LANG_NAME[s.language] || s.language), el('td', null, Number.isFinite(s.runtime_ms) ? formatMs(s.runtime_ms) : '-'),
        el('td', { class: 'dim' }, formatWhen(submittedAt(s)))))));
  });
}
const submissionId = s => s.id !== undefined ? s.id : s.submission_id;
const submittedAt = s => s.created_at || s.submitted_at || s.time;

function openSubmission(id) {
  if (leftTab() !== 'submissions') showLeft('submissions');
  setFocusMode(false);
  fillPanel('submissions', () => api('submission/' + enc(id)), s => [
    el('button', { type: 'button', class: 'btn quiet back', icon: 'prev', on: { click: renderSubmissions } }, 'All submissions'),
    el('div', { class: 'verdict' }, el('strong', null, verdictText(s)),
      Number.isFinite(s.total) ? el('span', null, s.passed + ' / ' + s.total + ' testcases passed') : null,
      Number.isFinite(s.runtime_ms) ? el('span', { class: 'dim' }, formatMs(s.runtime_ms)) : null, el('span', { class: 'dim' }, formatWhen(submittedAt(s)))),
    s.message ? el('pre', { class: 'message fail' }, String(s.message)) : null,
    el('div', { class: 'block-head' }, el('h3', null, LANG_NAME[s.language] || s.language), copyToEditor(s.code, s.language)),
    codeBlock(String(s.code), s.language)]);
}

/* ---------- notes ---------- */

const notes = { id: null, text: '', dirty: false, timer: 0 };

function renderNotes() {
  const p = work.problem;
  if (notes.id === p.id && $('panel-notes').querySelector('textarea')) return;
  fillPanel('notes', () => api('notes/' + enc(p.id)), reply => {
    Object.assign(notes, { id: p.id, text: reply.text || '', dirty: false });
    const area = el('textarea', { 'aria-label': 'Notes', placeholder: 'Write notes in markdown: ideas, mistakes, what to repeat.', spellcheck: 'true' });
    area.value = notes.text;
    const preview = el('div', { class: 'preview', tabindex: '0', hidden: true });
    const write = el('button', { type: 'button', class: 'seg', 'aria-pressed': 'true' }, 'Write'), read = el('button', { type: 'button', class: 'seg', 'aria-pressed': 'false' }, 'Preview');
    const show = on => {
      write.setAttribute('aria-pressed', String(!on));
      read.setAttribute('aria-pressed', String(on));
      area.hidden = on;
      preview.hidden = !on;
      if (on) preview.replaceChildren(area.value.trim() ? renderMarkdown(area.value) : el('p', { class: 'dim' }, 'Nothing to preview yet.'));
      else area.focus();
    };
    write.addEventListener('click', () => show(false));
    read.addEventListener('click', () => show(true));
    area.addEventListener('input', () => {
      notes.text = area.value;
      notes.dirty = true;
      noteStatus('Saving…');
      clearTimeout(notes.timer);
      notes.timer = setTimeout(flushNotes, 700);
    });
    return [el('div', { class: 'notes-head' }, el('div', { class: 'segments' }, write, read), el('span', { id: 'note-status', class: 'dim', role: 'status' }, notes.text ? 'Saved' : '')), area, preview];
  });
}
function noteStatus(text) { const s = $('note-status'); if (s) s.textContent = text; }

async function flushNotes(leaving) {
  clearTimeout(notes.timer);
  if (!notes.dirty) return;
  const { id, text } = notes;
  notes.dirty = false;
  try {
    await api('notes/' + enc(id), 'PUT', { text }, leaving === true ? { keepalive: true } : undefined);
    if (notes.id === id && !notes.dirty) noteStatus('Saved');
  } catch (err) {
    if (notes.id === id) {
      notes.dirty = true;
      noteStatus('Not saved. Retrying…');
      notes.timer = setTimeout(flushNotes, 5000);
    } else toast('Your notes for ' + id + ' were not saved: ' + err.message);
  }
}

/* ---------- language and drafts ---------- */

const draftKey = (id, lang) => 'draft:' + id + ':' + lang;
const starter = (p, lang) => p['starter_' + lang] || '';

function setLang(lang, remember = true) {
  const p = work.problem, langs = p.languages || [];
  work.lang = lang;
  if (remember) store.set('lang', lang);
  for (const l of LANGS) {
    const tab = $('lang-' + l);
    tab.setAttribute('aria-selected', String(l === lang));
    tab.disabled = !langs.includes(l);
    tab.title = tab.disabled ? 'This problem has no ' + LANG_NAME[l] + ' version' : '';
  }
  const draft = store.get(draftKey(p.id, lang));
  editor.set(draft === null ? starter(p, lang) : draft, lang);
  $('saved').textContent = draft === null ? '' : 'Saved';
  updateButtons();
  renderTestcase();
  renderResult();
  if (leftTab() === 'solutions') renderSolutions();
}

editor.onChange = () => {
  if (!work.problem) return;
  const code = editor.get();
  const ok = store.set(draftKey(work.problem.id, work.lang), code === starter(work.problem, work.lang) ? null : code);
  $('saved').textContent = ok ? 'Saved' : 'Not saved: browser storage is full or blocked';
};

async function resetCode() {
  const p = work.problem, lang = work.lang, text = starter(p, lang);
  if (editor.get() === text) return toast('This is already the starter code.');
  if (await ask({ title: 'Reset to the starter code', text: 'Your current ' + LANG_NAME[lang] + ' code will be replaced.', ok: 'Reset', danger: true })
    && work.problem === p && work.lang === lang) editor.replace(text);
}

async function lastSubmittedCode() {
  const p = work.problem, lang = work.lang;
  try {
    const mine = (await api('submissions/' + enc(p.id))).filter(s => s.language === lang);
    if (!mine.length) return toast('You have not submitted ' + LANG_NAME[lang] + ' code for this problem yet.');
    const s = await api('submission/' + enc(submissionId(mine[0])));
    if (work.problem === p && work.lang === lang) putInEditor(String(s.code), lang);
  } catch (err) { report(err); }
}

/* ---------- timer ---------- */

const timer = { mode: 'stopwatch', running: false, since: 0, elapsed: 0, minutes: 30, ...store.getJSON('timer', {}) };
const timerMs = () => timer.elapsed + (timer.running ? Date.now() - timer.since : 0);

function tickTimer() {
  let ms = timerMs();
  if (timer.mode === 'countdown') {
    ms = timer.minutes * 60000 - ms;
    if (ms <= 0) {
      ms = 0;
      if (timer.running) {
        Object.assign(timer, { running: false, elapsed: timer.minutes * 60000 });
        store.setJSON('timer', timer);
        toast('Time is up.');
        if (timer.redraw) timer.redraw();
      }
    }
  }
  const s = timer.mode === 'countdown' ? Math.ceil(ms / 1000) : Math.floor(ms / 1000);
  const text = (s >= 3600 ? Math.floor(s / 3600) + ':' : '') + pad(Math.floor(s / 60) % 60) + ':' + pad(s % 60);
  const idle = !timer.running && timer.elapsed === 0;
  $('timer-text').textContent = idle ? 'Timer' : text;
  $('timer').classList.toggle('running', timer.running);
  $('timer').classList.toggle('over', timer.mode === 'countdown' && !idle && ms === 0);
  return text;
}
function setTimer(change) {
  Object.assign(timer, change);
  const { mode, running, since, elapsed, minutes } = timer;
  store.setJSON('timer', { mode, running, since, elapsed, minutes });
  tickTimer();
}
function openTimer() {
  const body = el('div');
  const draw = () => {
    if (!body.isConnected && body.childNodes.length) return;
    const isOver = timer.mode === 'countdown' && timerMs() >= timer.minutes * 60000;
    const mode = (value, label) => el('button', { type: 'button', class: 'seg', 'aria-pressed': String(timer.mode === value),
      on: { click: () => { if (timer.mode !== value) { setTimer({ mode: value, running: false, elapsed: 0 }); draw(); } } } }, label);
    const minutes = el('input', { type: 'number', min: 1, max: 600, value: timer.minutes, disabled: timer.running });
    minutes.addEventListener('change', () => { setTimer({ minutes: Math.min(600, Math.max(1, Math.round(+minutes.value) || 30)), elapsed: 0 }); draw(); });
    body.replaceChildren(
      el('div', { class: 'segments' }, mode('stopwatch', 'Stopwatch'), mode('countdown', 'Countdown')),
      ...(timer.mode === 'countdown' ? [el('label', { class: 'setting' }, el('span', null, 'Minutes'), minutes)] : []),
      el('div', { class: 'row' },
        el('button', { type: 'button', class: 'btn primary', icon: timer.running ? 'pause' : 'play', disabled: isOver,
          on: { click: () => { setTimer(timer.running ? { running: false, elapsed: timerMs() } : { running: true, since: Date.now() }); draw(); } } },
        timer.running ? 'Pause' : timer.elapsed && !isOver ? 'Resume' : 'Start'),
        el('button', { type: 'button', class: 'btn', icon: 'reset', disabled: !timer.running && !timer.elapsed, on: { click: () => { setTimer({ running: false, elapsed: 0 }); draw(); } } }, 'Reset')));
  };
  draw();
  timer.redraw = draw;
  popover($('timer'), body, 'timer-menu');
}
