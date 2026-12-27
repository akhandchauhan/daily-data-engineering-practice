'use strict';
/* Routing, pane sizes, shortcuts and start-up. */

const route = { page: '', id: '' };

async function navigate() {
  closePopover();
  const [path, search] = location.hash.replace(/^#/, '').split('?');
  const m = path.match(/^\/problem\/(.+)$/);
  if (!m && path !== '/problems') {
    const saved = store.get('query');
    history.replaceState(null, '', '#/problems' + (saved ? '?' + saved : ''));
    return navigate();
  }
  route.page = m ? 'problem' : 'list';
  if (m) try { route.id = decodeURIComponent(m[1]); } catch { route.id = m[1]; }
  $('page-list').hidden = route.page !== 'list';
  $('page-problem').hidden = route.page !== 'problem';
  if (route.page === 'list') {
    flushNotes();
    readQuery(search || '');
    $('f-q').value = query.q;
    showListPage();
  } else {
    await openProblem(route.id);
    editor.refresh();
  }
}

async function start() {
  try {
    readQuery(store.get('query') || '');
    await loadData();
    if (query.q) await runSearch(query.q);
  } catch (err) {
    showBanner(err.message, start);
    return;
  }
  hideBanner();
  navigate();
  window.onhashchange = navigate;
}

/* ---------- layout ---------- */

function setupSplit(handle, name, initial, measure) {
  const apply = pct => {
    pct = Math.min(80, Math.max(15, pct));
    document.documentElement.style.setProperty('--' + name, pct.toFixed(2));
    handle.setAttribute('aria-valuenow', Math.round(pct));
    return pct;
  };
  let value = apply(parseFloat(store.get(name)) || initial);
  const done = () => { store.set(name, String(value)); editor.refresh(); };
  handle.addEventListener('pointerdown', e => {
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    handle.classList.add('dragging');
    document.body.classList.add('resizing');
    const move = ev => { value = apply(measure(ev)); };
    handle.addEventListener('pointermove', move);
    handle.addEventListener('lostpointercapture', () => {
      handle.removeEventListener('pointermove', move);
      handle.classList.remove('dragging');
      document.body.classList.remove('resizing');
      done();
    }, { once: true });
  });
  handle.addEventListener('dblclick', () => { value = apply(initial); done(); });
  handle.addEventListener('keydown', e => {
    const step = (name === 'split-v' ? { ArrowLeft: -2, ArrowRight: 2 } : { ArrowUp: 2, ArrowDown: -2 })[e.key];
    if (!step) return;
    e.preventDefault();
    value = apply(value + step);
    done();
  });
}

function setFocusMode(on) {
  const was = $('page-problem').classList.contains('focus');
  if (was === on) return;
  $('page-problem').classList.toggle('focus', on);
  $('focus-mode').setAttribute('aria-pressed', String(on));
  $('focus-mode').title = (on ? 'Leave focus mode' : 'Focus mode: editor only') + ' (Alt+Shift+F)';
  setConsoleOpen(!on);
  if (on) editor.focus();
}
const toggleFocusMode = () => setFocusMode(!$('page-problem').classList.contains('focus'));

function toggleFullscreen() {
  const change = document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
  change.catch(() => toast('The browser did not allow fullscreen.'));
}

/* ---------- shortcuts ---------- */

function openShortcuts() {
  const group = (title, rows) => [el('h3', null, title), el('dl', { class: 'keys' }, rows.map(([keys, what]) => [
    el('dt', null, keys.split('+').flatMap((k, n) => [n ? '+' : null, el('kbd', null, k)])), el('dd', null, what)]))];
  openDialog('Keyboard shortcuts', [
    ...group('Problem', [['Ctrl+Enter', 'Run the testcases'], ['Ctrl+Shift+Enter', 'Submit'], ['Alt+Shift+F', 'Focus mode'],
      ['Alt+Shift+K', 'Previous problem'], ['Alt+Shift+J', 'Next problem'], ['Alt+Shift+R', 'Random problem'], ['Alt+N', 'Set a testcase cell to NULL, or back']]),
    ...group('Editor', [['Tab', 'Accept autocomplete suggestion'], ['Ctrl+/', 'Comment or uncomment'], ['Ctrl+F', 'Find'], ['Ctrl+H', 'Find and replace'],
      ['Ctrl+Z', 'Undo'], ['Tab', 'Indent'], ['Shift+Tab', 'Remove indent']]),
    ...group('Problem list', [['/', 'Search']]), ...group('Everywhere', [['?', 'Show this help']]),
  ], null, 'shortcuts');
}

document.addEventListener('keydown', e => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName), onProblem = route.page === 'problem', modal = !!document.querySelector('dialog[open]');
  if (modal) return;
  const act = fn => { e.preventDefault(); e.stopPropagation(); if (!e.repeat) fn(); };
  if (onProblem && e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.altKey) return act(() => execute(e.shiftKey ? 'submit' : 'run'));
  if (onProblem && e.altKey && e.shiftKey && !e.ctrlKey) {
    const fn = { KeyF: toggleFocusMode, KeyK: () => go('prev'), KeyJ: () => go('next'), KeyR: () => randomProblem(work.problem && work.problem.id) }[e.code];
    if (fn) return act(fn);
  }
  if (typing || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === '?') act(openShortcuts);
  if (e.key === '/' && route.page === 'list') act(() => $('f-q').focus());
}, true);

/* Arrow keys move between tabs. */
document.addEventListener('keydown', e => {
  const tab = e.target.closest && e.target.closest('[role=tab]');
  if (!tab || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  const all = [...tab.closest('[role=tablist]').querySelectorAll('[role=tab]:not(:disabled)')];
  const to = all[(all.indexOf(tab) + (e.key === 'ArrowRight' ? 1 : -1) + all.length) % all.length];
  e.preventDefault();
  to.focus();
  to.click();
});

/* ---------- start ---------- */

for (const node of document.querySelectorAll('[data-icon]')) node.prepend(icon(node.dataset.icon));
setupListPage();
setupTextarea();
applySettings();
setupSplit($('split-v'), 'split-v', 45, e => {
  const box = $('layout').getBoundingClientRect();
  return (e.clientX - box.left) / box.width * 100;
});
setupSplit($('split-h'), 'split-h', 42, e => {
  const box = $('right-side').getBoundingClientRect();
  return (box.bottom - e.clientY) / box.height * 100;
});

$('banner-retry').addEventListener('click', () => { if (bannerRetry) bannerRetry(); });
$('open-drawer').addEventListener('click', openDrawer);
$('go-prev').addEventListener('click', () => go('prev'));
$('go-next').addEventListener('click', () => go('next'));
$('go-random').addEventListener('click', () => randomProblem(work.problem && work.problem.id));
$('run').addEventListener('click', () => execute('run'));
$('submit').addEventListener('click', () => execute('submit'));
$('timer').addEventListener('click', openTimer);
$('focus-mode').addEventListener('click', toggleFocusMode);
$('fullscreen').addEventListener('click', toggleFullscreen);
$('open-settings').addEventListener('click', openSettings);
$('open-help').addEventListener('click', openShortcuts);
$('find').addEventListener('click', () => editor.find());
$('last-code').addEventListener('click', lastSubmittedCode);
$('reset-code').addEventListener('click', resetCode);
for (const t of LEFT_TABS) $('tab-' + t).addEventListener('click', () => showLeft(t));
for (const l of LANGS) $('lang-' + l).addEventListener('click', () => { if (l !== work.lang) setLang(l); });
for (const t of ['testcase', 'result']) $('tab-' + t).addEventListener('click', () => { setConsoleOpen(true); showConsole(t); });
$('toggle-console').addEventListener('click', () => setConsoleOpen($('right-side').classList.contains('console-closed')));
addEventListener('pagehide', () => flushNotes(true));
setInterval(tickTimer, 500);
tickTimer();

loadCodeMirror();
start();
