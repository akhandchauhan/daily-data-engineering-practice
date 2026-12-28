# CLAUDE.md: PRACTICE_APP

Local LeetCode-style runner for the repo's SQL and pandas problems. Read `SPEC.md` for the file format and API; section V2 overrides earlier parts.

## Run
- `python PRACTICE_APP/server.py` from the repo root -> http://localhost:8000. MySQL must be running.
- One-time: set env `MYSQL_PWD`, then `python PRACTICE_APP/tools/setup_db.py` (creates the restricted user `lc_runner`).
- Tests (from `PRACTICE_APP/`): `python -m unittest discover -s tests`.

- After a change under `web/`, reload with Ctrl+F5. After a change to a `.py` file, restart the server.

## Editor behaviour (user's choices, keep them)
- Only Tab accepts an autocomplete suggestion. Enter always adds a new line.
- Enter keeps the current indentation, one level deeper after `(`, `[`, `{`, or a trailing `:` in pandas.
- Word wrap is on by default.
- Do not show the importer's `needs_review` notes in the UI.

## Layout
- `server.py` HTTP API and static files; `judge.py` comparison; `sql_runner.py`, `pandas_runner.py`, `sandbox_pandas.py` execution; `cases.py` custom testcases; `userdb.py` SQLite state.
- `web/` vanilla JS, no build step. `tests/stub_server.py` serves the UI with fake data on port 8010.
- `problems/<id>.json` one per problem, generated from the solution files.
- `tools/` `import_problems.py`, `build_expected.py`, `check_problem.py`, `setup_db.py`.

## Adding or changing a problem
1. `python PRACTICE_APP/tools/import_problems.py` (keeps edge tests).
2. `python PRACTICE_APP/tools/build_expected.py <id>`.
3. `python PRACTICE_APP/tools/check_problem.py <id>` to run the saved solutions against all tests.

## Rules
- Never hand-write a test's `expected`; it comes from `reference_sql`.
- The app and its tools never edit the `.sql` / `.ipynb` solution files.
- Never commit `config.json` or `data/`, and never write the MySQL root password into a file here.
- Tests and checks must use a temporary user database (`server.py <port> --user-db <path>`), never `data/user.db`.
- The pandas sandbox stops crashes and endless loops only; user code runs with your own Windows rights.
