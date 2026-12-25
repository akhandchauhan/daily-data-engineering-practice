# Practice app

Local LeetCode-style runner for the SQL and pandas problems in this repo.

## Start
MySQL must be running. From the repo root:

    python PRACTICE_APP/server.py

Then open http://localhost:8000. Stop with Ctrl+C.

First time on a new machine: set `MYSQL_PWD` to the MySQL root password and run
`python PRACTICE_APP/tools/setup_db.py`.

## Re-import after solving new problems
    python PRACTICE_APP/tools/import_problems.py
    python PRACTICE_APP/tools/build_expected.py --all

Edge tests already added are kept.

## Limits
- Your pandas code runs with your own Windows rights and has no memory limit.
- The code editor loads from a CDN; offline it becomes a plain text box.
