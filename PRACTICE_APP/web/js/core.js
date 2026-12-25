'use strict';
/* Shared helpers: DOM building, storage, API calls, dialogs, popovers, markdown.
   Text from files or the server only reaches the page as text nodes; innerHTML is never used. */

const $ = id => document.getElementById(id);
const LANGS = ['sql', 'pandas'];
const LANG_NAME = { sql: 'SQL', pandas: 'Pandas' };
const DIFFICULTIES = ['Easy', 'Medium', 'Hard'];

/* ---------- DOM ---------- */

function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === 'class') node.className = v || '';
    else if (k === 'on') for (const [ev, fn] of Object.entries(v)) node.addEventListener(ev, fn);
    else if (k === 'icon') node.append(icon(v));
    else if (v !== null && v !== undefined && v !== false) node.setAttribute(k, v === true ? '' : v);
  }
  node.append(...children.flat(3).filter(c => c !== null && c !== undefined && c !== false && c !== ''));
  return node;
}

const ICONS = {
  list: 'M2.5 4h11M2.5 8h11M2.5 12h11', prev: 'M10 3 5 8l5 5', next: 'M6 3l5 5-5 5',
  shuffle: 'M2 4.5h2.5l6 7H14M2 11.5h2.5l1.6-1.9M8.6 6.6l1.9-2.1H14M12 2.5l2 2-2 2M12 9.5l2 2-2 2',
  star: 'M8 1.8l1.9 3.9 4.3.6-3.1 3 .7 4.3L8 11.6l-3.8 2 .7-4.3-3.1-3 4.3-.6z',
  play: 'M4.5 2.8v10.4l8.5-5.2z', pause: 'M5 3v10M11 3v10',
  clock: 'M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 0 0 8 1.8M8 4.6V8l2.4 1.5',
  settings: 'M2 4h7M13 4h1M11 2.4v3.2M2 8h2M8 8h6M6 6.4v3.2M2 12h6M12 12h2M10 10.4v3.2',
  focus: 'M2 3h12v10H2zM5 6l2 2-2 2M8.5 10H11', full: 'M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10',
  plus: 'M8 3v10M3 8h10', trash: 'M3 4.5h10M6 4.5V2.8h4v1.7M4.5 4.5l.5 9h6l.5-9', pencil: 'M3 13l.7-3L11 2.7 13.3 5 6 12.3z',
  reset: 'M3.2 8a4.8 4.8 0 1 0 1.5-3.5M4.4 1.8v3h3', history: 'M2.6 6.2A5.6 5.6 0 1 1 2.4 9M2.4 3v3.3h3.3M8 5v3.2l2.2 1.3',
  bookmark: 'M4 2.5h8v11l-4-3-4 3z', close: 'M4 4l8 8M12 4l-8 8', check: 'M3 8.5 6.5 12 13 4.5',
  search: 'M7 2.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9M10.3 10.3 14 14', down: 'M4 6l4 4 4-4', up: 'M4 10l4-4 4 4',
  copy: 'M5.5 5.5h8v8h-8zM3 10.5h-.5v-8h8V3', keyboard: 'M1.8 4h12.4v8H1.8zM4 6.5h.5M7 6.5h.5M10 6.5h.5M5 9.5h6',
  sun: 'M8 5.2a2.8 2.8 0 1 0 0 5.6 2.8 2.8 0 0 0 0-5.6M8 1.5v1.6M8 12.9v1.6M1.5 8h1.6M12.9 8h1.6M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1',
  half: 'M8 2.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11M8 5.5v5M5.5 8h5',
};
function icon(name) {
  const NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg'), path = document.createElementNS(NS, 'path');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('class', 'icon icon-' + name);
  svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', ICONS[name]);
  svg.append(path);
  return svg;
}
const iconButton = (name, label, onClick, props) =>
  el('button', { type: 'button', class: 'icon-btn', title: label, 'aria-label': label, icon: name, on: { click: onClick }, ...props });

function statusMark(status) {
  if (status === 'solved') return el('span', { class: 'mark solved', role: 'img', title: 'Solved', 'aria-label': 'Solved', icon: 'check' });
  if (status === 'attempted') return el('span', { class: 'mark attempted', role: 'img', title: 'Attempted', 'aria-label': 'Attempted', icon: 'half' });
  return el('span', { class: 'mark' });
}
const difficultyTag = d => el('span', { class: 'diff ' + (DIFFICULTIES.includes(d) ? d : 'dim') }, d === 'Medium' ? 'Med.' : d || '-');

/* ---------- storage ---------- */

const store = {
  get(key) { try { return localStorage.getItem('practice:' + key); } catch { return null; } },
  set(key, value) {
    try {
      if (value === null) localStorage.removeItem('practice:' + key);
      else localStorage.setItem('practice:' + key, value);
      return true;
    } catch { return false; }
  },
  getJSON(key, fallback) {
    try { const v = JSON.parse(this.get(key)); return v === null ? fallback : v; } catch { return fallback; }
  },
  setJSON(key, value) { return this.set(key, value === null ? null : JSON.stringify(value)); },
};

/* ---------- API ---------- */

class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}
const SERVER_DOWN = 'Cannot reach the practice server. Start it with "python PRACTICE_APP/server.py", then retry.';

async function api(path, method = 'GET', body, options) {
  let res, data = null;
  try {
    res = await fetch('/api/' + path, {
      method, cache: 'no-store',
      headers: method === 'GET' ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body), ...options,
    });
  } catch {
    throw new ApiError(SERVER_DOWN, 0);
  }
  const text = await res.text().catch(() => '');
  let valid = true;
  if (text) try { data = JSON.parse(text); } catch { valid = false; }
  if (!res.ok) {
    const detail = data && (data.error || data.message);
    throw new ApiError(detail ? String(detail) : 'The server answered with an error (HTTP ' + res.status + ').', res.status);
  }
  if (!valid || (method === 'GET' && data === null)) throw new ApiError('The server sent a reply this page cannot read.', res.status);
  return data;
}
const enc = encodeURIComponent;

/* ---------- messages ---------- */

let bannerRetry = null;
function showBanner(message, retry) {
  $('banner-text').textContent = message;
  bannerRetry = retry || null;
  $('banner-retry').hidden = !retry;
  $('banner').hidden = false;
}
function hideBanner() { $('banner').hidden = true; }

function toast(message, action) {
  const box = el('div', { class: 'toast' }, el('span', null, message),
    action && el('button', { type: 'button', class: 'link', on: { click: () => { box.remove(); action.run(); } } }, action.label));
  $('toasts').append(box);
  setTimeout(() => box.remove(), action ? 7000 : 3500);
}
/* For small background actions: report a failure without taking over the page. */
const report = err => toast(err.status === undefined ? 'Something went wrong: ' + err.message : err.message);

/* ---------- dialogs ---------- */

function openDialog(title, content, buttons, className) {
  const before = document.activeElement;
  const dialog = el('dialog', { class: className || '', 'aria-label': title },
    el('form', { method: 'dialog' },
      el('div', { class: 'dialog-head' }, el('h2', null, title), iconButton('close', 'Close', () => dialog.close(''))),
      el('div', { class: 'dialog-body' }, content),
      buttons && el('div', { class: 'dialog-foot' }, buttons)));
  dialog.addEventListener('close', () => { dialog.remove(); if (before && before.isConnected) before.focus(); });
  dialog.addEventListener('mousedown', e => { if (e.target === dialog) dialog.close(''); });
  document.body.append(dialog);
  dialog.showModal();
  return dialog;
}

/* Asks a yes/no question, or for a line of text when `input` is given. Resolves to null when cancelled. */
function ask({ title, text, ok, danger, input }) {
  return new Promise(resolve => {
    const field = input && el('input', { type: 'text', required: true, maxlength: 60, value: input.value || '', 'aria-label': input.label, placeholder: input.label });
    const cancel = el('button', { type: 'button', class: 'btn' }, 'Cancel');
    const okButton = el('button', { type: 'submit', value: 'ok', class: 'btn ' + (danger ? 'danger' : 'primary') }, ok);
    const dialog = openDialog(title, [text && el('p', null, text), field], [cancel, okButton], 'small');
    cancel.addEventListener('click', () => dialog.close(''));
    dialog.addEventListener('close', () => {
      const value = field ? field.value.trim() : true;
      resolve(dialog.returnValue === 'ok' && value ? value : null);
    });
    if (field) field.select(); else okButton.focus();
  });
}

let closePopover = () => {};
function popover(anchor, content, className) {
  const wasOpen = anchor.getAttribute('aria-expanded') === 'true';
  closePopover();
  if (wasOpen) return null;
  const box = el('div', { class: 'popover ' + (className || ''), role: 'dialog', 'aria-label': anchor.getAttribute('aria-label') || 'Menu' }, content);
  document.body.append(box);
  const a = anchor.getBoundingClientRect(), b = box.getBoundingClientRect();
  box.style.left = Math.max(8, Math.min(a.left, innerWidth - b.width - 8)) + 'px';
  box.style.top = (a.bottom + 6 + b.height > innerHeight - 8 ? Math.max(8, a.top - b.height - 6) : a.bottom + 6) + 'px';
  anchor.setAttribute('aria-expanded', 'true');
  const outside = e => { if (!box.contains(e.target) && !anchor.contains(e.target)) closePopover(); };
  const key = e => { if (e.key === 'Escape') { e.stopPropagation(); closePopover(); anchor.focus(); } };
  document.addEventListener('mousedown', outside, true);
  document.addEventListener('keydown', key, true);
  closePopover = () => {
    document.removeEventListener('mousedown', outside, true);
    document.removeEventListener('keydown', key, true);
    anchor.setAttribute('aria-expanded', 'false');
    box.remove();
    closePopover = () => {};
  };
  const first = box.querySelector('button, input, select');
  if (first) first.focus();
  return box;
}

/* ---------- formatting ---------- */

function problemLabel(p) {
  if (/^ankit-/.test(p.id)) return 'A' + p.id.slice(6) + '. ' + p.title;
  return (p.number === null || p.number === undefined ? '' : p.number + '. ') + p.title;
}
const TOPIC_WORDS = { GROUPBY: 'Group by', CTE: 'CTE', DATE: 'Date', RECURSIVE: 'Recursive', LAG: 'Lag', CUM: 'cumulative', VS: 'vs' };
function pretty(topic) {
  return String(topic || '').split('/').map(part => {
    const words = part.split(/[_ ]+/).map(w => TOPIC_WORDS[w] || w.toLowerCase());
    const text = words.join(' ');
    return text.charAt(0).toUpperCase() + text.slice(1);
  }).join(' / ');
}
const formatMs = ms => ms >= 1000 ? (ms / 1000).toFixed(2) + ' s' : Math.round(ms) + ' ms';
const pad = n => String(n).padStart(2, '0');
const isoDay = d => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());

/* Server times are local time without a zone; numbers are Unix seconds. */
function parseTime(value) {
  if (typeof value === 'number') return new Date(value * (value < 1e11 ? 1000 : 1));
  const s = String(value || '');
  return new Date(/^\d{4}-\d\d-\d\d$/.test(s) ? s + 'T00:00:00' : s.replace(' ', 'T'));
}
function formatDay(value) {
  const d = parseTime(value);
  if (!value || isNaN(d)) return '-';
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}
function formatWhen(value) {
  const d = parseTime(value);
  return !value || isNaN(d) ? '-' : formatDay(value) + ', ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
}

/* ---------- markdown ---------- */

function inlineMd(text, parent) {
  const re = /`([^`\n]+)`|\*\*(?=\S)([\s\S]*?\S)\*\*/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    parent.append(text.slice(last, m.index));
    if (m[1] !== undefined) parent.append(el('code', null, m[1]));
    else { const strong = el('strong'); parent.append(strong); inlineMd(m[2], strong); }
    last = m.index + m[0].length;
    re.lastIndex = last;
  }
  parent.append(text.slice(last));
  return parent;
}

const RE_FENCE = /^\s*(`{3,}|~{3,})/;
const RE_HEAD = /^\s*(#{1,6})\s+(.*?)\s*#*$/;
const RE_ITEM = /^(\s*)(?:([-*•])|(\d+)[.)])\s+(.*)$/;
const RE_ASCII = /^\s*(\+[-=+]{2,}|\|.*\|\s*$)/;
const RE_LABEL = /^(Example(?: \d+)?|Input|Output|Explanation|Note|Notes|Constraints|Follow[- ]up|Table)(\s*:)(?=\s|$)/i;

function renderMarkdown(src) {
  const root = el('div', { class: 'md' });
  const lines = String(src || '').replace(/\r\n?/g, '\n').split('\n');
  const starts = l => RE_FENCE.test(l) || RE_HEAD.test(l) || RE_ITEM.test(l) || RE_ASCII.test(l);
  let i = 0;
  while (i < lines.length) {
    const line = lines[i], fence = line.match(RE_FENCE);
    if (fence) {
      const body = [];
      for (i++; i < lines.length && !lines[i].trim().startsWith(fence[1]); i++) body.push(lines[i]);
      i++;
      root.append(el('pre', { tabindex: '0' }, body.join('\n')));
    } else if (!line.trim()) {
      i++;
    } else if (RE_ASCII.test(line)) {
      const body = [];
      for (; i < lines.length && RE_ASCII.test(lines[i]); i++) body.push(lines[i]);
      root.append(el('pre', { tabindex: '0' }, body.join('\n')));
    } else if (RE_HEAD.test(line)) {
      const m = line.match(RE_HEAD);
      root.append(inlineMd(m[2], el('h' + Math.min(4, m[1].length + 1))));
      i++;
    } else if (RE_ITEM.test(line)) {
      i = renderMdList(lines, i, root);
    } else {
      const p = el('p');
      let prev = null;
      for (; i < lines.length && lines[i].trim() && !(prev !== null && starts(lines[i])); i++) {
        const text = lines[i].trim(), label = text.match(RE_LABEL);
        /* Statements are hard-wrapped: join a long unfinished line, keep the other line breaks. */
        if (prev !== null) p.append(prev.length > 58 && !/[.:;!?]$/.test(prev) && !label ? ' ' : el('br'));
        if (label) p.append(el('strong', null, label[0]));
        inlineMd(label ? text.slice(label[0].length) : text, p);
        prev = text;
      }
      root.append(p);
    }
  }
  return root;
}

function renderMdList(lines, i, parent) {
  const first = lines[i].match(RE_ITEM), indent = first[1].length, ordered = first[3] !== undefined;
  const list = el(ordered ? 'ol' : 'ul', ordered ? { start: first[3] } : null);
  parent.append(list);
  let item = null;
  while (i < lines.length) {
    const m = lines[i].match(RE_ITEM);
    if (m) {
      if (m[1].length > indent && item) { i = renderMdList(lines, i, item); continue; }
      if (m[1].length < indent || (m[3] !== undefined) !== ordered) break;
      item = inlineMd(m[4], el('li'));
      list.append(item);
      i++;
    } else if (lines[i].trim() && /^\s/.test(lines[i]) && !RE_FENCE.test(lines[i]) && !RE_ASCII.test(lines[i])) {
      item.append(' ');
      inlineMd(lines[i].trim(), item);
      i++;
    } else break;
  }
  return i;
}
