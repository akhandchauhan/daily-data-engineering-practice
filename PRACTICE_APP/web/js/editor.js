'use strict';
/* The code editor: a plain textarea that becomes CodeMirror 5 once the CDN files load.
   Also settings (font, tabs, key bindings, theme, wrap) and autocomplete. */

const CDN = 'https://cdnjs.cloudflare.com/ajax/libs/codemirror/5.65.16/';
const CM_STYLES = [
  ['codemirror.min.css', 'sha384-zaeBlB/vwYsDRSlFajnDd7OydJ0cWk+c2OWybl3eSUf6hW2EbhlCsQPqKr3gkznT'],
  ['addon/hint/show-hint.min.css', 'sha384-TU/qRI67N04B589luYdn1ZMRIGgJic3GB1WsvLJTRh92VO26vpxI4dCKiDtsR4fw'],
  ['addon/dialog/dialog.min.css', 'sha384-MomRjC6IKuGHk2XIFKXAwFx0gytd6+ZsF9pnFM3JWZV5izBqPgoLapxRqG1h5IKm'],
];
const CM_CORE = ['codemirror.min.js', 'sha384-ZYmwuq4n2gOcNxMSiJ6jyTj+BbIrilr7p6dlq6q5nmSWKmsH9UU4K1qqjycMkfmR'];
const CM_ADDONS = [
  ['mode/sql/sql.min.js', 'sha384-HxXmA1hLc56V6Ja4yfcCwAprmbnS4tuvKYS0qKG3t6oxOFMflcnYq5fOnt6wVCda'],
  ['mode/python/python.min.js', 'sha384-Xy+2exU6lBoT4OpUOtnQb+cUpn+nlJQEHvRobWVtwz6wIsw4oNoO7xyd/l8rYgMy'],
  ['addon/edit/closebrackets.min.js', 'sha384-69mJoUoPPF/C7qPs6lLjvXvrt6w225+rmxWqGO3a1glVjITdnnwPQOtG9FRTd2Ni'],
  ['addon/edit/matchbrackets.min.js', 'sha384-LjCI3E8qhhxXZvu7+FCvqx9eZYSowFvuJ7z54KsgI/BDPGKEuysqCg/vYiKHvC4Y'],
  ['addon/comment/comment.min.js', 'sha384-B6Af6BES5glvxvAPc9Vrl9t1lHx1k3iL8AcT1XmsmlEVZudSW8E+8CA1TxVbdQbj'],
  ['addon/hint/show-hint.min.js', 'sha384-qCnKPgNYgVO8RO19jShRRAfU75+KVnN1cQy+8CPX/TTwJsUEJ/EpnwKx2UOyLx8c'],
  ['addon/dialog/dialog.min.js', 'sha384-3COleknUtlGKoEOR9Wm7WKVRyS6ljwYU2x1ebD8nd6ujaLMqwY+q3F8+yDcefbXr'],
  ['addon/search/searchcursor.min.js', 'sha384-ILkploZWukdp1VMmzMnE+32H0mgy2e+w29evc4grALGOqIRGBgbBGrwkX7a6zK7y'],
  ['addon/search/search.min.js', 'sha384-v64L7YTJ/ullw5v36qIJcvWAxuEnRGu9E326vUV3Ro7sx4HCZHIDTphKO53htazT'],
  ['addon/runmode/runmode.min.js', 'sha384-/cmd3Km1T/tqET+aLxnD1Mm39cKeLo/PJND23EE1dPX1iF7ukaPcMvD0aX2gBS6d'],
  ['addon/selection/active-line.min.js', 'sha384-hcxaXyAtJ30s2NeDu1OHWsQRiHiWuYLTbI596+YFb+f2pFhzO0mDuahZziRPPDxg'],
];
const CM_KEYMAPS = {
  vim: ['keymap/vim.min.js', 'sha384-DlidtUdSavEUghGXpIXr2aM++HC3RMLDux675TC5dNunOL7pRBxKkrrkfarvcL8z'],
  emacs: ['keymap/emacs.min.js', 'sha384-fAZpV0DcDQ0vJQp3yXHw7sXXmjgXAjAMisi1Zq6gI/uIP4fTA65hxGPytaVApnAI'],
};
const MODES = { sql: 'text/x-mysql', pandas: 'text/x-python' };

const scripts = {};
function loadScript([path, integrity]) {
  if (!scripts[path]) {
    scripts[path] = new Promise((resolve, reject) => {
      document.head.append(el('script', { src: CDN + path, integrity, crossorigin: 'anonymous',
        on: { load: resolve, error: () => { delete scripts[path]; reject(new Error('Could not load ' + path)); } } }));
    });
  }
  return scripts[path];
}

/* ---------- settings ---------- */

const DEFAULT_SETTINGS = { fontSize: 14, tabSize: 4, keyMap: 'default', theme: 'dark', wrap: true, wrapByDefault: true };
const saved = store.getJSON('settings', {});
if (!saved.wrapByDefault) delete saved.wrap;          // saved before wrapping became the default
const settings = { ...DEFAULT_SETTINGS, ...saved };

function applySettings() {
  const root = document.documentElement;
  root.dataset.theme = settings.theme;
  root.style.setProperty('--code-size', settings.fontSize + 'px');
  const ta = $('code');
  ta.style.tabSize = settings.tabSize;
  ta.style.whiteSpace = settings.wrap ? 'pre-wrap' : 'pre';
  if (!editor.cm) return;
  editor.cm.setOption('tabSize', settings.tabSize);
  editor.cm.setOption('indentUnit', settings.tabSize);
  editor.cm.setOption('lineWrapping', settings.wrap);
  const map = settings.keyMap;
  const use = () => {
    if (settings.keyMap !== map) return;
    editor.cm.setOption('keyMap', map);
    editor.showCursor();
  };
  if (CM_KEYMAPS[map]) loadScript(CM_KEYMAPS[map]).then(use, () => toast('The ' + map + ' key bindings could not be downloaded.'));
  else use();
  editor.refresh();
}
function changeSetting(key, value) {
  settings[key] = value;
  store.setJSON('settings', settings);
  applySettings();
}

function openSettings() {
  const select = (key, label, options, off) => el('label', { class: 'setting' }, el('span', null, label),
    el('select', { disabled: off, on: { change: e => changeSetting(key, typeof DEFAULT_SETTINGS[key] === 'number' ? +e.target.value : e.target.value) } },
      options.map(([value, text]) => el('option', { value, selected: String(settings[key]) === String(value) }, text))));
  const plain = !editor.cm;
  openDialog('Settings', [
    select('theme', 'Theme', [['dark', 'Dark'], ['light', 'Light']]),
    select('fontSize', 'Font size', [12, 13, 14, 15, 16, 18, 20, 22].map(n => [n, n + ' px'])),
    select('tabSize', 'Tab size', [2, 4, 8].map(n => [n, n + ' spaces'])),
    select('keyMap', 'Key bindings', [['default', 'Standard'], ['vim', 'Vim'], ['emacs', 'Emacs']], plain),
    el('label', { class: 'setting' }, el('span', null, 'Wrap long lines'),
      el('input', { type: 'checkbox', checked: settings.wrap, on: { change: e => changeSetting('wrap', e.target.checked) } })),
    plain && el('p', { class: 'dim' }, 'The full editor could not be downloaded, so this is the plain one. Key bindings, autocomplete and find need an internet connection.'),
  ], [el('button', { type: 'submit', class: 'btn primary', value: 'ok' }, 'Done')], 'small');
}

/* ---------- editor ---------- */

const editor = {
  cm: null, lang: 'sql', silent: false, errorLine: null, onChange: () => {},
  get() { return this.cm ? this.cm.getValue() : $('code').value; },
  set(text, lang) {
    this.silent = true;
    this.lang = lang;
    this.errorLine = null;
    if (this.cm) {
      /* A new document per problem and language, so undo never crosses over. */
      this.cm.swapDoc(window.CodeMirror.Doc(text, MODES[lang]));
    } else $('code').value = text;
    this.silent = false;
    this.showCursor();
  },
  /* Replaces everything but can be undone with Ctrl+Z. */
  replace(text) {
    if (this.cm) {
      const last = this.cm.lastLine();
      this.cm.replaceRange(text, { line: 0, ch: 0 }, { line: last, ch: this.cm.getLine(last).length });
      this.cm.focus();
    } else {
      const ta = $('code');
      ta.focus();
      ta.select();
      insertText(ta, text);
    }
  },
  focus() { if (this.cm) this.cm.focus(); else $('code').focus(); },
  refresh() { if (this.cm) this.cm.refresh(); },
  find() {
    if (this.cm) { this.cm.focus(); this.cm.execCommand('findPersistent'); }
    else toast('Find needs the full editor, which could not be downloaded.');
  },
  markError(line) {
    this.clearError();
    if (this.cm && line >= 1 && line <= this.cm.lineCount()) {
      this.errorLine = this.cm.addLineClass(line - 1, 'background', 'error-line');
      this.cm.scrollIntoView({ line: line - 1, ch: 0 }, 60);
    }
  },
  clearError() {
    if (this.errorLine) this.cm.removeLineClass(this.errorLine, 'background', 'error-line');
    this.errorLine = null;
  },
  showCursor() {
    let line, col;
    if (this.cm) { const c = this.cm.getCursor(); line = c.line + 1; col = c.ch + 1; }
    else {
      const before = $('code').value.slice(0, $('code').selectionStart).split('\n');
      line = before.length;
      col = before[before.length - 1].length + 1;
    }
    const map = this.cm && this.cm.getOption('keyMap');
    $('cursor').textContent = (map && map !== 'default' ? map[0].toUpperCase() + map.slice(1) + '   ' : '') + 'Ln ' + line + ', Col ' + col;
  },
  upgrade() {
    const ta = $('code'), focused = document.activeElement === ta;
    const spaces = cm => cm.somethingSelected() ? cm.indentSelection('add') : cm.replaceSelection(' '.repeat(settings.tabSize), 'end', '+input');
    const comment = cm => cm.toggleComment({ lineComment: this.lang === 'sql' ? '--' : '#' });
    this.cm = window.CodeMirror.fromTextArea(ta, {
      theme: 'practice', mode: MODES[this.lang], lineNumbers: true, indentWithTabs: false, styleActiveLine: true,
      matchBrackets: true, autoCloseBrackets: { explode: '' }, hintOptions: { hint: completions, completeSingle: false, customKeys: HINT_KEYS },
      extraKeys: { Enter: cm => newline(cm, this.lang), Tab: spaces, 'Shift-Tab': 'indentLess', 'Ctrl-/': comment, 'Cmd-/': comment,
        'Ctrl-F': 'findPersistent', 'Cmd-F': 'findPersistent', 'Ctrl-H': 'replace' },
    });
    this.cm.getInputField().setAttribute('aria-label', 'Code editor');
    this.cm.on('change', () => { if (!this.silent) { this.clearError(); this.onChange(); } });
    this.cm.on('cursorActivity', () => this.showCursor());
    this.cm.on('inputRead', (cm, change) => {
      if (change.origin === '+input' && /^[\w.]$/.test(change.text[0]) && change.text.length === 1 && !cm.state.completionActive) cm.showHint();
    });
    applySettings();
    if (focused) this.cm.focus();
    document.dispatchEvent(new Event('editor-ready'));
  },
};

/* Enter keeps the indentation of the current line, one level deeper after an opening bracket (or ':' in Python).
   The language mode's own indent is not used, because it can jump left in the middle of a method chain. */
function nextIndent(before, lang) {
  const indent = before.match(/^[ \t]*/)[0];
  const opens = /[([{]\s*$/.test(before) || (lang !== 'sql' && /^[^#]*:\s*$/.test(before));
  return opens ? indent + ' '.repeat(settings.tabSize) : indent;
}

function newline(cm, lang) {
  if (cm.state.vim && !cm.state.vim.insertMode) return window.CodeMirror.Pass;
  cm.operation(() => {
    const ranges = cm.listSelections(), texts = ranges.map(r => '\n' + nextIndent(cm.getLine(r.from().line).slice(0, r.from().ch), lang));
    const from = ranges[0].from(), before = cm.getLine(from.line).slice(0, from.ch);
    const between = ranges.length === 1 && !cm.somethingSelected()
      && ['()', '[]', '{}'].includes(before.slice(-1) + cm.getLine(from.line).charAt(from.ch));
    cm.replaceSelections(texts, 'end', '+input');
    if (between) {                       // the closing bracket goes on its own line, the cursor stays between
      const cursor = cm.getCursor();
      cm.replaceRange('\n' + before.match(/^[ \t]*/)[0], cursor, cursor, '+input');
      cm.setCursor(cursor);
    }
    cm.scrollIntoView(null);
  });
}

function insertText(ta, text) {
  /* execCommand keeps the browser's undo history; setRangeText is the backup. */
  let ok = false;
  try { ok = text ? document.execCommand('insertText', false, text) : document.execCommand('delete'); } catch { /* use the backup */ }
  if (!ok) {
    ta.setRangeText(text, ta.selectionStart, ta.selectionEnd, 'end');
    ta.dispatchEvent(new Event('input'));
  }
}

function setupTextarea() {
  const ta = $('code');
  let escaped = false;
  ta.addEventListener('input', () => { if (!editor.silent) editor.onChange(); });
  for (const ev of ['keyup', 'click', 'input']) ta.addEventListener(ev, () => editor.showCursor());
  ta.addEventListener('keydown', e => {
    if (e.key === 'Escape') { escaped = true; return; }          // Esc then Tab leaves the editor
    if (e.key === 'Enter' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      const before = ta.value.slice(0, ta.selectionStart);
      insertText(ta, '\n' + nextIndent(before.slice(before.lastIndexOf('\n') + 1), editor.lang));
    }
    if (e.key === 'Tab' && !e.shiftKey && !escaped && !e.ctrlKey && !e.altKey) {
      e.preventDefault();
      const unit = ' '.repeat(settings.tabSize), { selectionStart: a, selectionEnd: b, value } = ta;
      if (value.slice(a, b).includes('\n')) {
        const from = value.lastIndexOf('\n', a - 1) + 1, block = value.slice(from, b).replace(/^(?=.)/gm, unit);
        ta.setSelectionRange(from, b);
        insertText(ta, block);
        ta.setSelectionRange(from, from + block.length);
      } else insertText(ta, unit);
    }
    if (e.key !== 'Shift') escaped = false;
  });
}

/* A read-only code block, coloured when CodeMirror is there. */
function codeBlock(code, lang) {
  const pre = el('pre', { class: 'code cm-s-practice', tabindex: '0' });
  if (window.CodeMirror && window.CodeMirror.runMode) window.CodeMirror.runMode(code, MODES[lang], pre);
  else pre.textContent = code;
  return pre;
}

/* ---------- autocomplete ---------- */
/* Only Tab accepts a suggestion. customKeys replaces the addon's defaults, so Enter types a new line. */
const HINT_KEYS = {
  Up: (cm, menu) => menu.moveFocus(-1), Down: (cm, menu) => menu.moveFocus(1),
  Tab: (cm, menu) => menu.pick(), Esc: (cm, menu) => menu.close(),
};

const SQL_WORDS = ('SELECT DISTINCT FROM WHERE GROUP BY ORDER HAVING LIMIT OFFSET JOIN INNER LEFT RIGHT CROSS ON USING UNION ALL WITH RECURSIVE AS AND OR NOT IN EXISTS BETWEEN LIKE '
  + 'REGEXP IS NULL CASE WHEN THEN ELSE END ASC DESC OVER PARTITION ROWS RANGE PRECEDING FOLLOWING UNBOUNDED CURRENT ROW INTERVAL DAY MONTH YEAR COUNT SUM AVG MIN MAX ROUND ROW_NUMBER '
  + 'RANK DENSE_RANK NTILE LAG LEAD FIRST_VALUE LAST_VALUE NTH_VALUE PERCENT_RANK CUME_DIST COALESCE IFNULL NULLIF IF CONCAT CONCAT_WS GROUP_CONCAT SEPARATOR SUBSTRING SUBSTRING_INDEX LEFT RIGHT '
  + 'LENGTH CHAR_LENGTH UPPER LOWER TRIM REPLACE REVERSE LPAD RPAD LOCATE DATEDIFF DATE_ADD DATE_SUB DATE_FORMAT TIMESTAMPDIFF STR_TO_DATE EXTRACT CURDATE NOW WEEKDAY DAYOFWEEK DAYNAME '
  + 'MONTHNAME QUARTER LAST_DAY CAST CONVERT SIGNED UNSIGNED DECIMAL CHAR DATE ABS MOD FLOOR CEIL POWER SQRT GREATEST LEAST ROLLUP TRUE FALSE').split(' ');
const PY_WORDS = ('import as def return lambda for in if elif else and or not is None True False with from len range list dict set tuple sorted zip enumerate sum min max print result pd np').split(' ');
const PD_ATTRS = ('DataFrame Series merge concat to_datetime to_numeric NaT NA isna notna cut qcut pivot_table groupby agg aggregate transform apply assign filter query loc iloc at iat head tail '
  + 'sort_values sort_index reset_index set_index rename drop drop_duplicates duplicated dropna fillna astype copy columns index values shape join pivot melt stack unstack explode '
  + 'rank shift diff cumsum cumcount cummax cummin rolling expanding ewm count sum mean median min max std var size nunique unique value_counts first last nth idxmax idxmin nlargest '
  + 'nsmallest isin between where mask map round abs clip str dt lower upper capitalize title strip contains startswith endswith replace split extract len cat year month day date '
  + 'days dayofweek day_name month_name strftime to_period to_frame to_list tolist to_dict ngroup ffill bfill interpolate any all eq ne gt lt ge le add sub mul div items itertuples '
  + 'select where nan').split(' ');
let schema = [];          // tables of the open problem

function completions(cm) {
  const cur = cm.getCursor(), before = cm.getLine(cur.line).slice(0, cur.ch);
  const word = /\w*$/.exec(before)[0], rest = before.slice(0, before.length - word.length);
  const token = cm.getTokenAt(cur), inString = /string/.test(token.type || ''), sql = editor.lang === 'sql';
  if (/comment/.test(token.type || '')) return null;
  const allColumns = schema.flatMap(t => t.columns.map(c => [c.name, 'column']));
  let options;
  if (/\.$/.test(rest)) {
    const owner = (/(\w+)\.$/.exec(rest) || [])[1];
    const own = schema.find(t => [t.sql_name, t.py_name].includes(owner)) || (sql && aliasTable(cm.getValue(), owner));
    const columns = own ? own.columns.map(c => [c.name, 'column']) : allColumns;
    options = sql ? columns : [...PD_ATTRS.map(w => [w, '']), ...columns];
    if (!sql && /\d\.$/.test(rest)) return null;
  } else if (inString) {
    if (sql) return null;
    options = allColumns;
  } else {
    if (!word) options = sql ? [...schema.map(t => [t.sql_name, 'table']), ...allColumns] : schema.map(t => [t.py_name, 'DataFrame']);
    else {
      const names = new Set((cm.getValue().match(/[A-Za-z_]\w{2,}/g) || []));
      names.delete(word);
      options = [...(sql ? [...schema.map(t => [t.sql_name, 'table']), ...allColumns] : schema.map(t => [t.py_name, 'DataFrame'])),
        ...[...new Set(sql ? SQL_WORDS : PY_WORDS)].map(w => [sql && word === word.toLowerCase() ? w.toLowerCase() : w, 'keyword']),
        ...[...names].map(n => [n, ''])];
    }
  }
  const seen = new Set(), low = word.toLowerCase();
  const list = options.filter(([text]) => {
    const key = text.toLowerCase();
    if (!key.startsWith(low) || text === word || seen.has(key)) return false;
    seen.add(key);
    return true;
  }).slice(0, 60).map(([text, kind]) => ({
    text, render: node => node.append(el('span', null, text), el('span', { class: 'hint-kind' }, kind)),
  }));
  return { list, from: { line: cur.line, ch: cur.ch - word.length }, to: cur };
}

function aliasTable(code, alias) {
  if (!alias) return null;
  for (const t of schema) {
    const name = t.sql_name.replace(/[^\w]/g, '\\$&');
    if (new RegExp('\\b' + name + '`?\\s+(?:as\\s+)?`?' + alias + '\\b', 'i').test(code)) return t;
  }
  return null;
}

/* ---------- start ---------- */

function loadCodeMirror() {
  const css = CM_STYLES.map(([path, integrity]) => new Promise((resolve, reject) => {
    /* Placed before style.css, so that ours wins. */
    document.head.prepend(el('link', { rel: 'stylesheet', href: CDN + path, integrity, crossorigin: 'anonymous', on: { load: resolve, error: reject } }));
  }));
  return Promise.all([...css, loadScript(CM_CORE)])
    .then(() => Promise.all(CM_ADDONS.map(loadScript)))
    .then(() => editor.upgrade())
    .catch(err => console.warn('Using the plain text editor.', err));
}
