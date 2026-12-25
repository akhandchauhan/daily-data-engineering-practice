# PRACTICE_APP: local LeetCode-style runner (SQL on MySQL, pandas)

Everything is stdlib Python + `mysql-connector-python` + pandas. No Flask. Run: `python PRACTICE_APP/server.py` -> http://localhost:8000
Repo root is the parent of PRACTICE_APP. Never modify the user's solution files (.sql/.ipynb), never commit, never push.

## Problem file: `PRACTICE_APP/problems/<id>.json`
id = `lc-<number>` (LeetCode) or `ankit-<PlaylistIndex>` (Ankit_ files). UTF-8, indent 1.

```json
{
 "id": "lc-1369", "number": 1369, "title": "Get the Second Most Recent Activity",
 "topic": "WINDOW_FUNCTION/RANKING", "difficulty": "Hard",
 "statement_md": "markdown; ASCII example tables kept inside ``` fences",
 "source_files": {"sql": "WINDOW_FUNCTION/.../x.sql", "pandas": "WINDOW_FUNCTION/.../x.ipynb"},
 "languages": ["sql", "pandas"],
 "tables": [
  {"sql_name": "UserActivity", "py_name": "user_activity",
   "columns": [{"name": "username", "type": "VARCHAR(50)"}, {"name": "startDate", "type": "DATE"}]}
 ],
 "ordered": false,
 "starter_sql": "-- Write your MySQL query below\n",
 "starter_pandas": "import pandas as pd\n\n# input DataFrames: user_activity\n# assign the answer DataFrame to `result`\nresult = ...\n",
 "solutions": {"sql": [{"label": "m1", "code": "..."}], "pandas": [{"label": "m1", "code": "..."}]},
 "reference_sql": "single SELECT/WITH statement, verified to match the sample",
 "tests": [
  {"name": "sample", "kind": "sample",
   "data": {"UserActivity": [["Alice", "2020-02-12"], ["Bob", "2020-02-11"]]},
   "expected": {"columns": ["username"], "rows": [["Alice"]]}},
  {"name": "ties on start date", "kind": "edge", "data": {...}, "expected": {...}}
 ],
 "needs_review": ["free-text reasons, e.g. 'multi-problem file', 'no sample result table parsed'"]
}
```
- `data` is keyed by `sql_name`; each row lists values in `columns` order. JSON values: number, string, null. Dates `YYYY-MM-DD`, datetimes `YYYY-MM-DD HH:MM:SS`.
- `expected` is filled by `tools/build_expected.py` (runs `reference_sql` on each test's data). Never hand-write it.
- `ordered` true only if the statement demands a specific row order.
- Tests whose expected is empty are allowed (empty result is a valid edge case).
- Pandas DataFrame from a table: columns by name; DATE/DATETIME/TIMESTAMP columns -> `datetime64`; INT/BIGINT -> int64 (float if nulls); FLOAT/DOUBLE/DECIMAL -> float64; others -> object.

## Judging (shared by SQL and pandas) - `judge.py`
- Same column count, names equal case-insensitively, in order.
- Cell normalisation: None/NaN/NaT -> null; bool -> int; Decimal/float/int -> number (compare with round(x, 4); an integral float equals the int); date/datetime/Timestamp -> `YYYY-MM-DD` when time is 00:00:00 else `YYYY-MM-DD HH:MM:SS`; str exact.
- `ordered` false: compare as multisets of rows (sorted by repr of normalised row); true: row by row.
- Verdicts per test: Accepted, Wrong Answer (with first diff), Runtime Error (message), Time Limit Exceeded. Overall: stop at first failing test for Submit; Run = sample tests only.

## Execution
- SQL: MySQL 8.4 at 127.0.0.1:3306. Setup (`tools/setup_db.py`, one-time, uses root via env `MYSQL_PWD`) creates user `lc_runner`@localhost (password in `PRACTICE_APP/config.json`, local-only) with all privileges only on `lc\_run\_%`.*. Each test: create schema `lc_run_<random>`, create tables from `tables[].columns` and insert `data`, run the user's script (multiple statements allowed, result = last statement that returns rows), `MAX_EXECUTION_TIME` 5s, drop schema in `finally`. Table names are used exactly as `sql_name`.
- pandas: new subprocess `python -I sandbox_pandas.py` per test, 10s timeout. Globals: `pd`, `np`, one DataFrame per table named `py_name` (a fresh copy). The user code must assign `result` (DataFrame, or Series -> `to_frame()`). Output returned as JSON on stdout.

## HTTP API (JSON, served by `server.py`, static files from `PRACTICE_APP/web/`)
- `GET /api/problems` -> `[{id, number, title, topic, difficulty, languages, status}]` (status from `progress.json`: `solved` | `attempted` | null; per language is not needed)
- `GET /api/problems/<id>` -> full problem file without `reference_sql`, without `expected`/`data` of edge tests (sample test data+expected included), plus `starter_*`.
- `POST /api/run` `{id, language, code}` -> `{verdict, results:[{name, kind, verdict, message, runtime_ms, actual:{columns,rows}|null, expected:{...}|null}]}` sample tests only.
- `POST /api/submit` same body -> all tests, stops at first failure; edge test details are hidden except the test name, verdict and message (first diff). Accepted marks the problem solved in `progress.json` (per language).
- `GET /api/solutions/<id>` -> `solutions` (the user's own code, shown on demand).
- `GET /api/progress` -> `{id: {sql: "solved"|"attempted", pandas: ...}}`.

## UI (`web/`): vanilla JS single page, no build step
Left: searchable/filterable problem list (topic, difficulty, language, status). Middle: statement. Right: language switch (SQL | Pandas), code editor (CodeMirror 5 from CDN with plain `<textarea>` fallback if the CDN fails), Run and Submit, result panel (verdict, per-test rows, expected vs actual table for sample), "My solutions" toggle. Code drafts kept in `localStorage` per problem+language. Dark theme.

# V2: full LeetCode problem-solving feature set (overrides anything above that conflicts)
Out of scope: discussion, contests, payments, accounts, company tags, global runtime percentiles. Do not show fake numbers for things we do not have.

## Problem list page (`#/problems`)
- Columns: status icon, number + title, topic, languages, difficulty (Easy green / Medium yellow / Hard red), my acceptance (accepted / total submissions, `-` if none), last solved date, star.
- Search by number, title or statement text. Filters, combinable: difficulty, status (Todo / Attempted / Solved), topic, language, starred, custom list. Filter chips with clear-all. Sort on every column. Filters live in the URL hash and survive reload.
- Pick random (from the filtered set). Progress panel: solved/total overall and per difficulty, current streak, one-year activity calendar.
- Custom lists: create, rename, delete, add/remove a problem. Built-in list: Starred.

## Problem page (`#/problem/<id>`)
- Left tabs: Description | Solutions (my own code, hidden until opened) | Submissions | Notes. Header: prev / next / random within the current filtered list, a slide-out problem list, star, status, timer (stopwatch and countdown).
- Right: editor on top, console below with tabs Testcase | Test Result. All splits draggable, sizes remembered. Focus mode: editor only.
- Editor: SQL / Pandas switch, reset to starter (confirm first), retrieve last submitted code, settings (font size, tab size, key bindings standard/vim/emacs, theme dark/light, line wrap), autocomplete with keywords plus this problem's table and column names, bracket matching, comment toggle, find/replace, fullscreen, saved indicator, shortcuts help dialog.
- Testcase: tabs Case 1..n, each an editable grid per table (add/delete row, NULL toggle), add case (clones the current one), delete, reset to the sample. Up to 8 cases.
- Test Result (Run): per case Input, stdout (pandas print output), Output, Expected; differing cells highlighted. Runtime Error shows the message, with the line number relative to the user's code.
- Submit: Accepted view (tests passed n/n, runtime, link to the submission, next problem), otherwise "x / n testcases passed" with the FAILING test's input, output and expected, and a "Use as testcase" button. Later tests are not revealed.
- Submissions: table of verdict, language, runtime, time; click shows the code with "copy to editor". Notes: markdown with preview, autosaved.

## API changes
- `GET /api/problems` items also have `starred`, `accepted`, `submitted`, `last_solved`, `lists`, `status` and `status_by_language`.
- `POST /api/run` takes optional `cases: [{<sql_name>: rows}]`. Expected for custom cases is computed by running `reference_sql` on them. Invalid case data -> 400 with a clear message. Results: `{name, verdict, message, line, runtime_ms, stdout, input, actual, expected, diff_cells: [[row, col]]}`.
- `POST /api/submit` -> `{submission_id, verdict, passed, total, runtime_ms, failed: <one result as above> | null}`.
- `GET /api/submissions/<problem_id>`, `GET /api/submission/<submission_id>` (includes code).
- `GET|PUT /api/notes/<problem_id>` `{text}`; `PUT /api/star/<problem_id>` `{starred}`.
- `GET|POST /api/lists`, `PUT|DELETE /api/lists/<list_id>`, `PUT|DELETE /api/lists/<list_id>/problems/<problem_id>`.
- `GET /api/stats` -> `{solved, total, by_difficulty, streak, calendar: {"YYYY-MM-DD": count}}`; all dates local time.
- `GET /api/search?q=` -> matching ids (number, title, statement).
- User state is in SQLite `PRACTICE_APP/data/user.db` (gitignored), replacing `progress.json`.
- An `ordered: false` problem still displays rows in the order returned.
