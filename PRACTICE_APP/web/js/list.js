'use strict';
/* The problem list page, and the filtered list that the problem page walks through. */

const data = { problems: [], lists: [], stats: null, hits: { q: '', ids: null } };
const EMPTY_QUERY = { q: '', diff: '', status: '', topic: '', lang: '', star: '', list: '', sort: '', dir: '' };
let query = { ...EMPTY_QUERY };

/* ---------- data ---------- */

async function loadData() {
  const [problems, lists, stats] = await Promise.all([api('problems'), api('lists'), api('stats')]);
  /* Update known problems in place: buttons already on the page hold on to these objects. */
  const known = new Map(data.problems.map(p => [p.id, p]));
  data.problems = problems.map(p => Object.assign(known.get(p.id) || {}, p, { lists: (p.lists || []).map(String) }));
  data.lists = lists;
  data.stats = stats;
}

let searchToken = 0;
async function runSearch(q) {
  const token = ++searchToken;
  data.hits = { q: '', ids: null };
  if (!q) return;
  const ids = await api('search?q=' + enc(q));
  if (token === searchToken) data.hits = { q, ids: new Set(ids.map(x => x && x.id ? x.id : x)) };
}

const byNumber = (a, b) => /^ankit-/.test(a.id) - /^ankit-/.test(b.id) || (a.number || 0) - (b.number || 0) || a.id.localeCompare(b.id);
const STATUS_RANK = { solved: 2, attempted: 1 };
const COLUMNS = [
  { key: 'status', label: 'Status', value: p => STATUS_RANK[p.status] || 0 },
  { key: 'title', label: 'Title', compare: byNumber },
  { key: 'topic', label: 'Topic', value: p => pretty(p.topic) },
  { key: 'lang', label: 'Language', value: p => (p.languages || []).join() },
  { key: 'acceptance', label: 'Accepted', value: p => p.submitted ? p.accepted / p.submitted : -1 },
  { key: 'difficulty', label: 'Difficulty', value: p => DIFFICULTIES.indexOf(p.difficulty) },
  { key: 'solved', label: 'Last solved', value: p => p.last_solved ? +parseTime(p.last_solved) : 0 },
  { key: 'star', label: 'Star', value: p => p.starred ? 1 : 0 },
];

function filteredProblems(f = query) {
  const words = f.q.toLowerCase().split(/\s+/).filter(Boolean);
  const hits = f.q && data.hits.q === f.q ? data.hits.ids : null;
  const shown = data.problems.filter(p => {
    const text = (problemLabel(p) + ' ' + p.id).toLowerCase();
    return (!words.length || words.every(w => text.includes(w)) || (hits && hits.has(p.id)))
      && (!f.diff || p.difficulty === f.diff)
      && (!f.status || (p.status || 'todo') === f.status)
      && (!f.topic || p.topic === f.topic || String(p.topic).startsWith(f.topic + '/'))
      && (!f.lang || (p.languages || []).includes(f.lang))
      && (!f.star || p.starred)
      && (!f.list || p.lists.includes(f.list));
  });
  const col = COLUMNS.find(c => c.key === f.sort) || COLUMNS[1], sign = f.dir === 'desc' ? -1 : 1;
  const compare = col.compare || ((a, b) => {
    const x = col.value(a), y = col.value(b);
    return typeof x === 'string' ? x.localeCompare(y) : x - y;
  });
  return shown.sort((a, b) => sign * compare(a, b) || byNumber(a, b));
}

function randomProblem(exceptId) {
  const pool = filteredProblems().filter(p => p.id !== exceptId);
  if (!pool.length) return toast('There is no other problem in this list.');
  location.hash = '#/problem/' + enc(pool[Math.floor(Math.random() * pool.length)].id);
}

/* ---------- the filters live in the hash ---------- */

function queryHash() {
  const params = new URLSearchParams(Object.entries(query).filter(([, v]) => v));
  return '#/problems' + (String(params) ? '?' + params : '');
}
function readQuery(text) {
  const params = new URLSearchParams(text);
  query = Object.fromEntries(Object.keys(EMPTY_QUERY).map(k => [k, params.get(k) || '']));
  store.set('query', String(params) || null);
}
function setQuery(change) {
  Object.assign(query, change);
  history.replaceState(null, '', queryHash());
  store.set('query', queryHash().split('?')[1] || null);
  renderList();
}

/* ---------- rendering ---------- */

let searchTimer = 0;
async function showListPage() {
  document.title = 'Problems';
  if (query.list && !data.lists.some(l => String(l.id) === query.list)) setQuery({ list: '' });
  renderList();
  renderProgress();
  if (query.q && data.hits.q !== query.q) searchStatements();
}
function searchStatements() {
  runSearch(query.q).then(renderList).catch(report);
}

function renderList() {
  for (const k of ['diff', 'status', 'lang']) $('f-' + k).value = query[k];
  if (document.activeElement !== $('f-q')) $('f-q').value = query.q;
  $('f-star').setAttribute('aria-pressed', String(!!query.star));
  renderTopics();
  renderLists();
  renderChips();

  $('problem-head').replaceChildren(...COLUMNS.map(c => {
    const on = c.key === (query.sort || 'title'), desc = query.dir === 'desc';
    const sort = () => {
      setQuery(on ? { sort: c.key, dir: desc ? '' : 'desc' } : { sort: c.key, dir: ['status', 'solved', 'star', 'acceptance'].includes(c.key) ? 'desc' : '' });
      $('problem-head').querySelector('.col-' + c.key + ' button').focus();
    };
    return el('th', { class: 'col-' + c.key, scope: 'col', 'aria-sort': on ? (desc ? 'descending' : 'ascending') : null },
      el('button', { type: 'button', on: { click: sort } }, c.label, on && icon(desc ? 'down' : 'up')));
  }), el('th', { class: 'col-lists' }, el('span', { class: 'sr-only' }, 'Lists')));

  const shown = filteredProblems(), total = data.problems.length;
  $('list-count').textContent = shown.length === total ? total + ' problems' : shown.length + ' of ' + total + ' problems';
  $('pick-random').disabled = !shown.length;
  $('problem-rows').replaceChildren(...shown.map(problemRow));
  $('list-empty').hidden = shown.length > 0;
  $('list-empty').textContent = !total ? 'No problems yet. Run the importer to create them.'
    : query.list && !data.problems.some(p => p.lists.includes(query.list)) ? 'This list is empty. Add problems with the bookmark button in a row.'
    : 'No problems match these filters.';
}

function problemRow(p) {
  const row = el('tr', null,
    el('td', { class: 'col-status' }, statusMark(p.status)),
    el('td', { class: 'col-title' }, el('a', { href: '#/problem/' + enc(p.id) }, problemLabel(p))),
    el('td', { class: 'col-topic dim' }, pretty(p.topic)),
    el('td', { class: 'col-lang dim' }, (p.languages || []).map(l => LANG_NAME[l] || l).join(', ')),
    el('td', { class: 'col-acceptance', title: p.submitted ? p.accepted + ' accepted of ' + p.submitted + ' submitted' : 'No submissions yet' },
      p.submitted ? [Math.round(p.accepted / p.submitted * 100) + '%', el('span', { class: 'dim' }, ' (' + p.accepted + '/' + p.submitted + ')')] : '-'),
    el('td', { class: 'col-difficulty' }, difficultyTag(p.difficulty)),
    el('td', { class: 'col-solved dim' }, formatDay(p.last_solved)),
    el('td', { class: 'col-star' }, starButton(p, renderList)),
    el('td', { class: 'col-lists' }, listsButton(p)));
  row.addEventListener('click', e => {
    if (!e.target.closest('a, button') && !String(getSelection())) location.hash = '#/problem/' + enc(p.id);
  });
  return row;
}

function starButton(p, after) {
  const set = b => {
    b.setAttribute('aria-pressed', String(!!p.starred));
    b.title = p.starred ? 'Remove the star' : 'Star this problem';
    b.setAttribute('aria-label', b.title);
  };
  const button = iconButton('star', '', async () => {
    const want = !p.starred;
    button.disabled = true;
    try {
      await api('star/' + enc(p.id), 'PUT', { starred: want });
      p.starred = want;
      set(button);
      after();
    } catch (err) { report(err); }
    button.disabled = false;
  }, { class: 'icon-btn star' });
  set(button);
  return button;
}

/* ---------- custom lists ---------- */

function listsButton(p) {
  const button = iconButton('bookmark', 'Add to a list', () => {
    const body = el('div');
    const draw = () => body.replaceChildren(
      ...(data.lists.length ? data.lists.map(l => {
        const id = String(l.id);
        const box = el('input', { type: 'checkbox', checked: p.lists.includes(id) });
        box.addEventListener('change', async () => {
          const on = box.checked;
          box.disabled = true;
          try {
            await api('lists/' + enc(id) + '/problems/' + enc(p.id), on ? 'PUT' : 'DELETE');
            p.lists = on ? [...p.lists, id] : p.lists.filter(x => x !== id);
            mark();
          } catch (err) { box.checked = !on; report(err); }
          box.disabled = false;
          if (route.page === 'list') renderLists();
        });
        return el('label', { class: 'check' }, box, l.name);
      }) : [el('p', { class: 'dim' }, 'You have no lists yet.')]),
      el('button', { type: 'button', class: 'btn', icon: 'plus', on: { click: async () => {
        const made = await createList();
        if (made && body.isConnected) draw();
      } } }, 'New list'));
    draw();
    popover(button, body, 'lists-menu');
  }, { 'aria-expanded': 'false' });
  const mark = () => button.classList.toggle('on', p.lists.length > 0);
  mark();
  return button;
}

async function createList() {
  const name = await ask({ title: 'New list', ok: 'Create', input: { label: 'List name' } });
  if (!name) return null;
  try {
    const made = await api('lists', 'POST', { name });
    data.lists = await api('lists');
    if (route.page === 'list') renderLists();
    return made;
  } catch (err) { report(err); return null; }
}
async function renameList(list) {
  const name = await ask({ title: 'Rename list', ok: 'Rename', input: { label: 'List name', value: list.name } });
  if (!name || name === list.name) return;
  try { await api('lists/' + enc(list.id), 'PUT', { name }); list.name = name; renderList(); } catch (err) { report(err); }
}
async function deleteList(list) {
  const yes = await ask({ title: 'Delete list', text: 'Delete "' + list.name + '"? The problems in it stay.', ok: 'Delete', danger: true });
  if (!yes) return;
  try {
    await api('lists/' + enc(list.id), 'DELETE');
    data.lists = data.lists.filter(l => l !== list);
    for (const p of data.problems) p.lists = p.lists.filter(x => x !== String(list.id));
    if (query.list === String(list.id)) setQuery({ list: '' }); else renderList();
  } catch (err) { report(err); }
}

function renderLists() {
  const entry = (label, count, on, pick, extra) => el('li', { class: on ? 'on' : '' },
    el('button', { type: 'button', class: 'pick', 'aria-current': on ? 'true' : null, on: { click: pick } }, el('span', null, label), el('span', { class: 'dim count' }, String(count))), extra);
  $('lists').replaceChildren(
    el('ul', null,
      entry('All problems', data.problems.length, !query.list && !query.star, () => setQuery({ list: '', star: '' })),
      entry('Starred', data.problems.filter(p => p.starred).length, !query.list && !!query.star, () => setQuery({ list: '', star: '1' }))),
    el('div', { class: 'lists-head' }, el('h2', null, 'My lists'), iconButton('plus', 'New list', createList)),
    data.lists.length ? el('ul', null, data.lists.map(l => {
      const id = String(l.id);
      return entry(l.name, data.problems.filter(p => p.lists.includes(id)).length, query.list === id, () => setQuery({ list: id, star: '' }),
        el('span', { class: 'row-tools' }, iconButton('pencil', 'Rename ' + l.name, () => renameList(l)), iconButton('trash', 'Delete ' + l.name, () => deleteList(l))));
    })) : el('p', { class: 'dim' }, 'Group problems you want to repeat.'));
}

/* ---------- topics and chips ---------- */

function topicOptions() {
  const topics = new Set();
  for (const p of data.problems) {
    const parts = String(p.topic || '').split('/');
    parts.forEach((_, n) => { if (parts[0]) topics.add(parts.slice(0, n + 1).join('/')); });
  }
  return [...topics].sort();
}
function renderTopics() {
  $('f-topic').replaceChildren(el('option', { value: '' }, 'Topic'), ...topicOptions().map(t =>
    el('option', { value: t }, '\u00a0\u00a0\u00a0'.repeat(t.split('/').length - 1) + pretty(t.split('/').pop()))));
  $('f-topic').value = query.topic;
}

function renderChips() {
  const list = data.lists.find(l => String(l.id) === query.list);
  const chips = [
    ['q', query.q && 'Search: ' + query.q], ['diff', query.diff], ['status', query.status && query.status[0].toUpperCase() + query.status.slice(1)],
    ['topic', query.topic && pretty(query.topic)], ['lang', LANG_NAME[query.lang]], ['star', query.star && 'Starred'], ['list', list && 'List: ' + list.name],
  ].filter(([, label]) => label);
  $('chips').replaceChildren(...chips.map(([key, label]) =>
    el('button', { type: 'button', class: 'chip', title: 'Remove this filter', 'aria-label': 'Remove filter ' + label, on: { click: () => { if (key === 'q') $('f-q').value = ''; setQuery({ [key]: '' }); } } }, label, icon('close'))),
  ...(chips.length ? [el('button', { type: 'button', class: 'link', on: { click: () => {
    $('f-q').value = '';
    setQuery({ q: '', diff: '', status: '', topic: '', lang: '', star: '', list: '' });
  } } }, 'Clear all')] : []));
}

/* ---------- progress and calendar ---------- */

function renderProgress() {
  const s = data.stats, by = s.by_difficulty || {};
  const bar = (label, solved, total, cls) => el('div', { class: 'bar-row' },
    el('span', { class: cls }, label), el('span', { class: 'bar' }, el('i', { class: 'fill ' + cls, style: 'width:' + (total ? solved / total * 100 : 0) + '%' })),
    el('span', { class: 'num' }, solved + ' / ' + total));
  $('progress').replaceChildren(
    el('div', { class: 'solved-panel' },
      el('div', { class: 'solved-total' }, el('strong', null, String(s.solved)), el('span', { class: 'dim' }, ' / ' + s.total + ' solved')),
      DIFFICULTIES.map(d => { const v = by[d] || {}; return bar(d, v.solved || 0, v.total || 0, d); })),
    calendar(s.calendar || {}, s.streak || 0));
}

function calendar(counts, streak) {
  const today = new Date(), start = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 364);
  start.setDate(start.getDate() - start.getDay());
  const weeks = [], months = [];
  let total = 0, active = 0;
  for (const d = new Date(start); d <= today; d.setDate(d.getDate() + 1)) {
    if (d.getDay() === 0) weeks.push([]);
    const n = counts[isoDay(d)] || 0;
    if (d.getDate() === 1) months.push([weeks.length, d.toLocaleDateString('en-GB', { month: 'short' })]);
    total += n;
    active += n > 0;
    weeks[weeks.length - 1].push(el('i', { class: 'day l' + (n === 0 ? 0 : n < 2 ? 1 : n < 4 ? 2 : n < 7 ? 3 : 4),
      title: (n === 1 ? '1 submission' : (n || 'No') + ' submissions') + ' on ' + formatDay(isoDay(d)) }));
  }
  return el('div', { class: 'calendar' },
    el('div', { class: 'calendar-head' }, el('span', null, el('strong', null, String(total)), total === 1 ? ' submission in the past year' : ' submissions in the past year'),
      el('span', { class: 'dim' }, 'Active days: ' + active), el('span', { class: 'dim' }, 'Current streak: ' + streak + (streak === 1 ? ' day' : ' days'))),
    el('div', { class: 'weeks', role: 'img', 'aria-label': total + ' submissions on ' + active + ' days in the past year' }, weeks.map(w => el('div', { class: 'week' }, w))),
    el('div', { class: 'months dim', 'aria-hidden': 'true' }, months.map(([col, name]) => el('span', { style: 'grid-column:' + col }, name))));
}

function setupListPage() {
  $('f-q').addEventListener('input', () => {
    clearTimeout(searchTimer);
    setQuery({ q: $('f-q').value.trim() });
    searchTimer = setTimeout(searchStatements, 250);
  });
  for (const k of ['diff', 'status', 'topic', 'lang']) $('f-' + k).addEventListener('change', e => setQuery({ [k]: e.target.value }));
  $('f-star').addEventListener('click', () => setQuery({ star: query.star ? '' : '1' }));
  $('pick-random').addEventListener('click', () => randomProblem());
  $('list-theme').addEventListener('click', () => changeSetting('theme', settings.theme === 'dark' ? 'light' : 'dark'));
  $('list-help').addEventListener('click', openShortcuts);
}
