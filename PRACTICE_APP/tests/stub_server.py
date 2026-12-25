"""Fake backend for working on web/ without MySQL. Same API shapes as SPEC.md (V2), fake data in memory.

Run: python PRACTICE_APP/tests/stub_server.py [port]   -> http://localhost:8010

A word in the code you send picks the reply:
  "wrong"    Wrong Answer on the first case   "boom"    Runtime Error on line 2
  "slow"     3 s wait, Time Limit Exceeded    "edge"    Submit fails on a hidden test
  "print"    stdout is filled                 "http500" HTTP 500
  otherwise  Accepted
"""
import copy
import datetime as dt
import json
import re
import sys
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

WEB = Path(__file__).resolve().parent.parent / "web"

ACTIVITY_MD = """Table: UserActivity
```
+---------------+---------+
| Column Name   | Type    |
+---------------+---------+
| username      | varchar |
| activity      | varchar |
| startDate     | Date    |
| endDate       | Date    |
+---------------+---------+
```
This table may contain duplicate rows. It holds information about the activity that
each user performed in a period of time.

Write a solution to show the **second most recent activity** of each user.

- If the user only has one activity, return that one.
- A user cannot perform more than one activity at the same time.
  1. nested ordered item
  2. another with `tiv_2016 * 2`

Return the result table in **any order**.

## Example 1

Markup must stay text: <img src=x onerror="document.title='XSS'"> <b>not bold</b> & a < b.

Input:
UserActivity table:
+------------+--------------+
| username   | activity     |
+------------+--------------+
| Alice      | Travel       |
+------------+--------------+
Explanation: this table has no fence.
"""


def table(sql_name, py_name, *cols):
    return {"sql_name": sql_name, "py_name": py_name,
            "columns": [{"name": n, "type": t} for n, t in cols]}


def problem(pid, number, title, topic, difficulty, languages, tables, data, expected, statement=None, review=()):
    names = ", ".join(t["py_name"] for t in tables)
    return {
        "id": pid, "number": number, "title": title, "topic": topic, "difficulty": difficulty,
        "statement_md": statement or f"Solve **{title}**.\n\nReturn the result in any order.",
        "source_files": {}, "languages": languages, "tables": tables, "ordered": False,
        "starter_sql": "-- Write your MySQL query below\n",
        "starter_pandas": f"import pandas as pd\n\n# input DataFrames: {names}\n"
                          "# assign the answer DataFrame to `result`\nresult = ...\n",
        "tests": [{"name": "sample", "kind": "sample", "data": data, "expected": expected},
                  {"name": "single row per user", "kind": "edge"}, {"name": "empty input", "kind": "edge"},
                  {"name": "ties", "kind": "edge"}],
        "needs_review": list(review),
    }


ACTIVITY = table("UserActivity", "user_activity", ("username", "VARCHAR(50)"), ("activity", "VARCHAR(50)"),
                 ("startDate", "DATE"), ("endDate", "DATE"))
INSURANCE = table("Insurance", "insurance", ("pid", "INT"), ("tiv_2015", "FLOAT"), ("tiv_2016", "FLOAT"),
                  ("lat", "FLOAT"), ("lon", "FLOAT"))
EMPLOYEE = table("Employee", "employee", ("id", "INT"), ("name", "VARCHAR(50)"), ("managerId", "INT"))
DEPARTMENT = table("Department", "department", ("id", "INT"), ("name", "VARCHAR(50)"))

_all = [
    problem("lc-1369", 1369, "Get the Second Most Recent Activity", "WINDOW_FUNCTION/RANKING", "Hard",
            ["sql", "pandas"], [ACTIVITY],
            {"UserActivity": [["Alice", "Travel", "2020-02-12", "2020-02-20"],
                              ["Alice", "Dancing", "2020-02-21", "2020-02-23"],
                              ["Alice", "Travel", "2020-02-24", None],
                              ["Bob", "", "2020-02-11", "2020-02-18"]]},
            {"columns": ["username", "activity", "startDate", "endDate"],
             "rows": [["Alice", "Dancing", "2020-02-21", "2020-02-23"], ["Bob", "", "2020-02-11", None]]},
            ACTIVITY_MD),
    problem("lc-585", 585, "Investments in 2016", "GROUPBY", "Medium", ["sql", "pandas"], [INSURANCE],
            {"Insurance": [[1, 10, 5, 10, 10], [2, 20, 20, 20, 20], [3, 10, 30, 20, 20], [4, 10, 40, 40, 40]]},
            {"columns": ["tiv_2016"], "rows": [[45.0]]}),
    problem("lc-570", 570, "Managers with at Least 5 Direct Reports", "JOIN/INNER", "Medium", ["sql"],
            [EMPLOYEE, DEPARTMENT],
            {"Employee": [[101, "John", None], [102, "Dan", 101]], "Department": [[1, "IT"]]},
            {"columns": ["name"], "rows": []}, review=["no sample result table parsed"]),
    problem("lc-183", 183, "Customers Who Never Order", "JOIN/LEFT", "Easy", ["pandas"], [EMPLOYEE],
            {"Employee": [[n, f"name {n}", None if n % 3 else n] for n in range(1, 251)]},
            {"columns": ["name"], "rows": [["name 1"]]}),
    problem("ankit-024", 24, "Salary comparison (Google)", "WINDOW_FUNCTION", "Medium", ["sql"], [EMPLOYEE],
            {"Employee": [[1, "Asha", None]]}, {"columns": ["name"], "rows": [["Asha"]]}),
]
_topics = ["GROUPBY", "JOIN/INNER", "WINDOW_FUNCTION/LAG_LEAD", "DATE_TIME", "RECURSIVE_CTE", "CASE WHEN", "STRING"]
for _n in range(60):
    _all.append(problem(f"lc-{2000 + _n * 7}", 2000 + _n * 7, f"Generated Practice Problem {_n + 1}", _topics[_n % 7],
                        ["Easy", "Medium", "Hard"][_n % 3], ["sql", "pandas"] if _n % 4 else ["sql"], [EMPLOYEE],
                        {"Employee": [[1, "Asha", None]]}, {"columns": ["name"], "rows": [["Asha"]]}))
PROBLEMS = {p["id"]: p for p in _all}
SOLUTIONS = {"lc-1369": {
    "sql": [{"label": "m1", "code": "WITH cte AS (\n    SELECT *, COUNT(*) OVER (PARTITION BY username) AS cnt\n"
                                    "    FROM UserActivity\n)\nSELECT * FROM cte WHERE cnt < 2;"},
            {"label": "m2", "code": "SELECT 2; -- second approach"}],
    "pandas": [{"label": "m1", "code": "result = user_activity.copy()"}]}}

NOW = dt.datetime.now().replace(microsecond=0)
SUBMISSIONS, NOTES, STARS = [], {"lc-1369": "## Idea\n- rank by `startDate`\n"}, {"lc-585"}
LISTS = {1: {"id": 1, "name": "Window functions revision", "problem_ids": ["lc-1369", "ankit-024"]}}


def add_submission(pid, language, verdict, code, when=None, passed=4, total=4, ms=23.4):
    SUBMISSIONS.append({"id": len(SUBMISSIONS) + 1, "problem_id": pid, "language": language, "verdict": verdict,
                        "passed": passed, "total": total, "runtime_ms": ms, "code": code,
                        "created_at": str(when or dt.datetime.now().replace(microsecond=0))})
    return len(SUBMISSIONS)


for _n in range(150):
    _p = _all[(_n * 5) % 40]
    _ok = _n % 3 != 1
    add_submission(_p["id"], _p["languages"][0], "Accepted" if _ok else "Wrong Answer", f"-- try {_n}\nSELECT {_n};",
                   NOW - dt.timedelta(days=(150 - _n) * 2 % 340 if _n < 146 else 149 - _n), 4 if _ok else 1)


def mine(pid):
    return [s for s in SUBMISSIONS if s["problem_id"] == pid]


def summary(p):
    subs, by_lang = mine(p["id"]), {}
    for s in subs:
        if s["verdict"] == "Accepted" or s["language"] not in by_lang:
            by_lang[s["language"]] = "solved" if s["verdict"] == "Accepted" else "attempted"
    good = [s for s in subs if s["verdict"] == "Accepted"]
    return {**{k: p[k] for k in ("id", "number", "title", "topic", "difficulty", "languages")},
            "starred": p["id"] in STARS, "accepted": len(good), "submitted": len(subs),
            "last_solved": max((s["created_at"] for s in good), default=None),
            "lists": [n for n, l in LISTS.items() if p["id"] in l["problem_ids"]],
            "status": "solved" if good else "attempted" if subs else None, "status_by_language": by_lang}


def stats():
    items = [summary(p) for p in _all]
    calendar = {}
    for s in SUBMISSIONS:
        calendar[s["created_at"][:10]] = calendar.get(s["created_at"][:10], 0) + 1
    day, streak = dt.date.today(), 0
    while str(day) in calendar:
        streak, day = streak + 1, day - dt.timedelta(days=1)
    return {"solved": sum(i["status"] == "solved" for i in items), "total": len(items),
            "by_difficulty": {d: {"solved": sum(i["status"] == "solved" and i["difficulty"] == d for i in items),
                                  "total": sum(i["difficulty"] == d for i in items)} for d in ("Easy", "Medium", "Hard")},
            "streak": streak, "calendar": calendar}


def result(prob, name, data, code):
    expected = prob["tests"][0]["expected"]
    res = {"name": name, "verdict": "Accepted", "message": "", "line": None, "runtime_ms": 23.4,
           "stdout": "   username\n0  Alice\n" if "print" in code else "", "input": data,
           "actual": expected, "expected": expected, "diff_cells": [], "expected_diff_cells": []}
    if "boom" in code:
        res.update(verdict="Runtime Error", actual=None, line=2,
                   message="1064 (42000): You have an error in your SQL syntax;\n  near 'boom' at line 2 <script>")
    elif "slow" in code:
        time.sleep(3)
        res.update(verdict="Time Limit Exceeded", message="Stopped after 5 s", actual=None, runtime_ms=5000)
    elif "wrong" in code:
        rows = copy.deepcopy(expected["rows"])
        cells = [[len(rows) - 1, 0]] if rows else [[0, 0]]
        if rows:
            rows[-1][0] = "Carol"
        else:
            rows = [["extra"]]
        res.update(verdict="Wrong Answer", message=f"Row {len(rows)}, column 1 differs", diff_cells=cells,
                   expected_diff_cells=cells if expected["rows"] else [],
                   actual={"columns": expected["columns"], "rows": rows})
    return res


def check_cases(prob, cases):
    """Returns an error message for bad case data, like the real server's 400."""
    for n, case in enumerate(cases, 1):
        for t in prob["tables"]:
            for r, row in enumerate(case.get(t["sql_name"], []), 1):
                for value, col in zip(row, t["columns"]):
                    where = f"Case {n}, {t['sql_name']} row {r}, {col['name']}"
                    if value is None:
                        continue
                    if col["type"].startswith("INT") and not isinstance(value, int):
                        return f"{where}: {value!r} is not a whole number"
                    if col["type"] == "DATE" and not re.fullmatch(r"\d{4}-\d\d-\d\d", str(value)):
                        return f"{where}: {value!r} is not a date (YYYY-MM-DD)"
    return None


class Handler(SimpleHTTPRequestHandler):
    def reply(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

    def do_GET(self):
        url = urlsplit(self.path)
        if not url.path.startswith("/api/"):
            return super().do_GET()
        kind, _, key = unquote(url.path[5:]).partition("/")
        known = key in PROBLEMS
        if kind == "problems" and not key:
            return self.reply([summary(p) for p in _all])
        if kind == "stats":
            return self.reply(stats())
        if kind == "lists":
            return self.reply(list(LISTS.values()))
        if kind == "search":
            q = parse_qs(url.query).get("q", [""])[0].lower()
            return self.reply([p["id"] for p in _all
                               if q in f"{p['number']} {p['title']} {p['statement_md']}".lower()])
        if kind == "problems" and known:
            return self.reply(PROBLEMS[key])
        if kind == "solutions" and known:
            return self.reply(SOLUTIONS.get(key, {"sql": [], "pandas": []}))
        if kind == "submissions" and known:
            return self.reply([{k: v for k, v in s.items() if k != "code"} for s in reversed(mine(key))])
        if kind == "submission" and key.isdigit() and 0 < int(key) <= len(SUBMISSIONS):
            return self.reply(SUBMISSIONS[int(key) - 1])
        if kind == "notes" and known:
            return self.reply({"text": NOTES.get(key, "")})
        return self.reply({"error": "not found"}, 404)

    def do_POST(self):
        body = self.body()
        if self.path == "/api/lists":
            name = str(body.get("name", "")).strip()
            if not name or any(l["name"] == name for l in LISTS.values()):
                return self.reply({"error": "A list needs a new, non-empty name"}, 400)
            new = max(LISTS, default=0) + 1
            LISTS[new] = {"id": new, "name": name, "problem_ids": []}
            return self.reply(LISTS[new])
        prob, code, language = PROBLEMS.get(body.get("id")), body.get("code", ""), body.get("language")
        if self.path not in ("/api/run", "/api/submit") or not prob:
            return self.reply({"error": "not found"}, 404)
        if "http500" in code:
            return self.reply({"error": "MySQL is not running on 127.0.0.1:3306"}, 500)
        sample = prob["tests"][0]["data"]
        if self.path == "/api/run":
            cases = body.get("cases") or [sample]
            error = check_cases(prob, cases)
            if error:
                return self.reply({"error": error}, 400)
            results = [result(prob, f"Case {n}", c, code if n == 1 else "") for n, c in enumerate(cases, 1)]
            verdict = next((r["verdict"] for r in results if r["verdict"] != "Accepted"), "Accepted")
            return self.reply({"verdict": verdict, "results": results})
        failed, passed, total = result(prob, "sample", sample, code), 0, len(prob["tests"])
        if failed["verdict"] == "Accepted":
            failed, passed = None, total
            if "edge" in code:
                hidden = {name: rows[:1] for name, rows in sample.items()}
                failed, passed = result(prob, "single row per user", hidden, "wrong"), 1
        verdict = failed["verdict"] if failed else "Accepted"
        new = add_submission(prob["id"], language, verdict, code, passed=passed, total=total)
        return self.reply({"submission_id": new, "verdict": verdict, "passed": passed, "total": total,
                           "runtime_ms": 87.2, "failed": failed})

    def do_PUT(self):
        body, parts = self.body(), unquote(self.path[5:]).split("/")
        if parts[0] == "notes" and parts[1] in PROBLEMS:
            NOTES[parts[1]] = body["text"]
            return self.reply({"text": body["text"]})
        if parts[0] == "star" and parts[1] in PROBLEMS:
            (STARS.add if body["starred"] else STARS.discard)(parts[1])
            return self.reply({"starred": body["starred"]})
        found = LISTS.get(int(parts[1])) if parts[0] == "lists" and parts[1].isdigit() else None
        if found and len(parts) == 2:
            found["name"] = body["name"]
            return self.reply(found)
        if found and parts[3] in PROBLEMS:
            if parts[3] not in found["problem_ids"]:
                found["problem_ids"].append(parts[3])
            return self.reply(found)
        return self.reply({"error": "not found"}, 404)

    def do_DELETE(self):
        parts = unquote(self.path[5:]).split("/")
        found = LISTS.get(int(parts[1])) if parts[0] == "lists" and parts[1].isdigit() else None
        if not found:
            return self.reply({"error": "not found"}, 404)
        if len(parts) == 2:
            del LISTS[found["id"]]
        elif parts[3] in found["problem_ids"]:
            found["problem_ids"].remove(parts[3])
        return self.reply({"ok": True})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8010
    print(f"stub on http://localhost:{port}", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(WEB))).serve_forever()
    except KeyboardInterrupt:
        pass
