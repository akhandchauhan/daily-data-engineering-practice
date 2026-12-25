"""Every HTTP endpoint, against a server with fixture problems and a temporary user.db."""
import datetime as dt
import http.client
import json
import socket
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from helpers import FIXTURES, NoLeftovers, fixture

import config
from server import PracticeServer

GOOD = fixture("lc-9002")["reference_sql"]
SAMPLE = fixture("lc-9002")["tests"][0]["data"]


class Api(NoLeftovers, unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "web").mkdir()
        (root / "web" / "index.html").write_text("<p>home</p>", encoding="utf-8")
        (root / "web" / "app.js").write_text("1", encoding="utf-8")
        (root / "secret.txt").write_text("secret", encoding="utf-8")
        self.db = root / "user.db"
        self.server = PracticeServer(0, FIXTURES, self.db, root / "web")
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def raw(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            c.request(method, path, body, headers or {})
            r = c.getresponse()
            return r.status, r.read(), r.headers
        finally:
            c.close()

    def call(self, method, path, body=None, status=200):
        data = None if body is None else json.dumps(body)
        headers = {} if body is None else {"Content-Type": "application/json"}
        got, raw, _ = self.raw(method, path, data, headers)
        self.assertEqual(got, status, raw[:500])
        return json.loads(raw)

    def submit(self, code=GOOD, pid="lc-9002", language="sql", **kw):
        return self.call("POST", "/api/submit", {"id": pid, "language": language, "code": code}, **kw)

    def run_code(self, code=GOOD, pid="lc-9002", language="sql", status=200, **kw):
        return self.call("POST", "/api/run", {"id": pid, "language": language, "code": code, **kw}, status)

    # -- safety
    def test_never_uses_the_real_user_db(self):
        self.assertNotEqual(self.server.user.path, config.USER_DB)
        self.assertTrue(self.db.exists())

    def test_foreign_hosts_and_origins(self):
        for host in ("evil.com", "evil.com:8000", "127.0.0.1.evil.com", "", "localhost:x"):
            self.assertEqual(self.raw("GET", "/api/problems", headers={"Host": host})[0], 403, host)
        self.assertEqual(self.raw("GET", "/api/problems", headers={"Host": f"localhost:{self.port}"})[0], 200)
        body = json.dumps({"name": "x"})
        js = {"Content-Type": "application/json"}
        for origin in ("http://evil.com", "null", "http://localhost:1"):
            self.assertEqual(self.raw("POST", "/api/lists", body, {**js, "Origin": origin})[0], 403)
        ok = {**js, "Origin": f"http://localhost:{self.port}"}
        self.assertEqual(self.raw("POST", "/api/lists", body, ok)[0], 201)

    def test_content_type_and_bodies(self):
        for ctype in ("text/plain", "application/x-www-form-urlencoded", ""):
            self.assertEqual(self.raw("POST", "/api/run", "{}", {"Content-Type": ctype})[0], 415)
        js = {"Content-Type": "application/json"}
        for body in ("{", "[]", "", "[" * 100000):
            self.assertEqual(self.raw("POST", "/api/run", body, js)[0], 400)
        for body in ('{"name": "\\ud800"}', '{"\\udfff": 1}'):   # lone surrogates
            self.assertEqual(self.raw("POST", "/api/lists", body, js)[0], 400, body)
        self.assertEqual(self.raw("POST", "/api/run", None, {**js, "Content-Length": "99999999"})[0], 413)
        self.assertEqual(self.raw("OPTIONS", "/api/run")[0], 501)
        self.assertEqual(self.raw("DELETE", "/api/run")[0], 405)

    def test_static_files_and_traversal(self):
        status, body, headers = self.raw("GET", "/")
        self.assertEqual((status, body), (200, b"<p>home</p>"))
        self.assertIn("javascript", self.raw("GET", "/app.js")[2]["Content-Type"])
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%5csecret.txt", "/x/../../secret.txt",
                     "/C:/Windows/win.ini", "//C:/Windows/win.ini", "/index.html::$DATA", "/%00", "/nope",
                     "/" + str(self.db), "/%252e%252e/secret.txt"):
            self.assertEqual(self.raw("GET", path.replace("\\", "%5C"))[0], 404, path)
        for pid in ("..%2Ffixtures%2Flc-9001", "..%5Clc-9001", "lc-9001.json", "nope", "%00", "C:"):
            for api in ("problems", "solutions", "submissions", "notes"):
                self.assertEqual(self.raw("GET", f"/api/{api}/{pid}")[0], 404, pid)

    def test_only_listens_locally(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        with self.assertRaises(OSError):    # a second server must not share the port
            PracticeServer(self.port, FIXTURES, self.db, self.server.web_dir)
        s = socket.create_connection(("127.0.0.1", self.port))
        s.close()

    # -- problems
    def test_problem_list(self):
        items = self.call("GET", "/api/problems")
        self.assertEqual([p["number"] for p in items], [9001, 9002, 9003, 9004])
        self.assertEqual(set(items[0]), {
            "id", "number", "title", "topic", "difficulty", "languages", "starred", "accepted",
            "submitted", "last_solved", "lists", "status", "status_by_language"})
        self.assertEqual(items[0]["status_by_language"], {"sql": None, "pandas": None})

    def test_problem_hides_the_answers(self):
        p = self.call("GET", "/api/problems/lc-9001")
        self.assertNotIn("reference_sql", p)
        self.assertNotIn("solutions", p)
        self.assertIn("expected", p["tests"][0])
        self.assertEqual(set(p["tests"][1]), {"name", "kind"})
        self.assertIn("starter_sql", p)
        self.assertEqual(self.call("GET", "/api/solutions/lc-9001")["sql"][0]["label"], "m1")

    def test_search(self):
        def ids(q):
            return self.call("GET", f"/api/search?q={q}")
        self.assertEqual(ids("9003"), ["lc-9003"])
        self.assertEqual(ids("BONUS"), ["lc-9002"])
        self.assertEqual(ids("salary"), ["lc-9001"])       # only in the statement
        self.assertEqual(ids("first+login"), ["lc-9004"])
        self.assertEqual(ids("90"), ["lc-9001", "lc-9002", "lc-9003", "lc-9004"])
        self.assertEqual((ids(""), ids("zzz")), ([], []))

    # -- run
    def test_run_the_sample(self):
        for language, code in (("sql", GOOD), ("pandas", "print(1)\nresult = employee[['name', 'bonus']].head(2)")):
            out = self.run_code(code, language=language)
            self.assertEqual(out["verdict"], "Accepted", out)
            r, = out["results"]
            self.assertLessEqual({"name", "verdict", "message", "line", "runtime_ms", "stdout", "input",
                                  "actual", "expected", "diff_cells"}, set(r))
            self.assertEqual(r["input"], SAMPLE)
        self.assertEqual(r["stdout"], "1\n")
        self.assertEqual(self.call("GET", "/api/submissions/lc-9002"), [])

    def test_run_custom_cases(self):
        case = {"Employee": [["7", "Zed", "10"], [8, "Yan", None], [9, "Rich", 5000]]}
        out = self.run_code("SELECT name, bonus FROM Employee WHERE bonus < 1000", cases=[SAMPLE, case])
        self.assertEqual([r["name"] for r in out["results"]], ["Case 1", "Case 2"])
        r = out["results"][1]
        self.assertEqual(r["expected"]["rows"], [["Zed", 10], ["Yan", None]])
        self.assertEqual((r["verdict"], r["actual"]["rows"]), ("Wrong Answer", [["Zed", 10]]))
        self.assertEqual(r["input"], {"Employee": [[7, "Zed", 10], [8, "Yan", None], [9, "Rich", 5000]]})
        out = self.run_code("result = employee[employee.bonus.isna()][['name','bonus']]", language="pandas",
                            cases=[{"Employee": [[1, "A", None]]}, {"Employee": []}])
        self.assertEqual(out["verdict"], "Accepted", out)

    def test_run_reports_line_and_diff(self):
        r = self.run_code("SELECT name,\n nope FROM Employee")["results"][0]
        self.assertEqual((r["verdict"], r["line"], r["actual"]), ("Runtime Error", 2, None))
        r = self.run_code("SELECT name, IF(name = 'Dan', 1, bonus) AS bonus FROM Employee WHERE empId < 3")["results"][0]
        self.assertEqual(r["diff_cells"], [[1, 1]])

    def test_bad_cases(self):
        for cases, part in [([], "1 to 8"), ([SAMPLE] * 9, "1 to 8"), ("x", "list"), ([{}], "missing"),
                            ([{"Employee": [[1, "A"]]}], "3 values"),
                            ([SAMPLE, {"Employee": [["x", "A", 1]]}], "Case 2, table Employee, row 1, column empId"),
                            ([{"Employee": [], "mysql.user": []}], "unknown table")]:
            self.assertIn(part, self.run_code(cases=cases, status=400)["error"])

    def test_bad_run_requests(self):
        self.run_code(pid="nope", status=404)
        self.run_code(pid=["x"], status=404)
        self.run_code(language="python", status=400)
        self.run_code(code=None, status=400)

    # -- submit
    def test_submit(self):
        out = self.submit()
        self.assertEqual((out["verdict"], out["passed"], out["total"], out["failed"]), ("Accepted", 3, 3, None))
        out = self.submit("SELECT name, bonus FROM Employee WHERE bonus < 1000 OR name = 'Dan'")
        self.assertEqual((out["verdict"], out["passed"], out["total"]), ("Wrong Answer", 1, 3))
        failed = out["failed"]
        self.assertEqual(failed["name"], "all bonuses are NULL")
        self.assertEqual(failed["input"], {"Employee": [[1, "A", None], [2, None, None]]})
        self.assertEqual(len(failed["expected"]["rows"]), 2)
        self.assertNotIn("no NULL at all", json.dumps(out))
        # the failing input can be used as a custom case
        self.assertEqual(self.run_code(cases=[failed["input"]])["verdict"], "Accepted")

        rows = self.call("GET", "/api/submissions/lc-9002")
        self.assertEqual([r["verdict"] for r in rows], ["Wrong Answer", "Accepted"])
        self.assertNotIn("code", rows[0])
        one = self.call("GET", f"/api/submission/{rows[1]['id']}")
        self.assertEqual((one["code"], one["language"], one["passed"]), (GOOD, "sql", 3))
        self.call("GET", "/api/submission/999", status=404)
        self.call("GET", "/api/submission/x", status=404)

    def test_status_and_acceptance(self):
        self.submit("SELECT 1", language="sql")
        item = self.call("GET", "/api/problems")[1]
        self.assertEqual((item["status"], item["accepted"], item["submitted"], item["last_solved"]),
                         ("attempted", 0, 1, None))
        self.submit()
        self.submit("SELECT 1")
        self.submit("result = 1", language="pandas")
        item = self.call("GET", "/api/problems")[1]
        self.assertEqual((item["status"], item["accepted"], item["submitted"]), ("solved", 1, 4))
        self.assertEqual(item["status_by_language"], {"sql": "solved", "pandas": "attempted"})
        self.assertTrue(item["last_solved"].startswith(dt.date.today().isoformat()))
        self.assertEqual(self.call("GET", "/api/progress")["lc-9002"], item["status_by_language"])

    # -- notes, stars, lists, stats
    def test_notes(self):
        self.assertEqual(self.call("GET", "/api/notes/lc-9001")["text"], "")
        self.call("PUT", "/api/notes/lc-9001", {"text": "# näive ✓"})
        self.assertEqual(self.call("GET", "/api/notes/lc-9001")["text"], "# näive ✓")
        self.call("PUT", "/api/notes/lc-9001", {"text": ""})
        self.assertEqual(self.call("GET", "/api/notes/lc-9001"), {"text": "", "updated_at": None})
        self.call("PUT", "/api/notes/lc-9001", {"text": 5}, 400)
        self.call("PUT", "/api/notes/nope", {"text": "x"}, 404)

    def test_star(self):
        self.assertEqual(self.call("PUT", "/api/star/lc-9001", {"starred": True}), {"starred": True})
        self.call("PUT", "/api/star/lc-9001", {"starred": True})
        self.assertTrue(self.call("GET", "/api/problems")[0]["starred"])
        self.assertTrue(self.call("GET", "/api/problems/lc-9001")["starred"])
        self.call("PUT", "/api/star/lc-9001", {"starred": False})
        self.assertFalse(self.call("GET", "/api/problems")[0]["starred"])
        self.call("PUT", "/api/star/lc-9001", {"starred": "yes"}, 400)

    def test_lists(self):
        a = self.call("POST", "/api/lists", {"name": "  Window   functions "}, 201)
        self.assertEqual((a["name"], a["problems"]), ("Window functions", []))
        for name, status in (("window FUNCTIONS", 409), ("Starred", 409), (" ", 400), ("x" * 81, 400), (3, 400)):
            self.call("POST", "/api/lists", {"name": name}, status)
        url = f"/api/lists/{a['id']}"
        self.assertEqual(self.call("PUT", url + "/problems/lc-9002")["problems"], ["lc-9002"])
        self.call("PUT", url + "/problems/lc-9002")
        self.call("PUT", url + "/problems/nope", status=404)
        self.assertEqual(self.call("GET", "/api/problems")[1]["lists"], [a["id"]])
        b = self.call("POST", "/api/lists", {"name": "Again"}, 201)
        self.assertEqual([x["name"] for x in self.call("GET", "/api/lists")], ["Again", "Window functions"])
        self.call("PUT", f"/api/lists/{b['id']}", {"name": "Window functions"}, 409)
        self.assertEqual(self.call("PUT", url, {"name": "Ranking"})["name"], "Ranking")
        self.assertEqual(self.call("DELETE", url + "/problems/lc-9002")["problems"], [])
        self.call("PUT", url + "/problems/lc-9003")
        self.call("DELETE", url)
        self.call("DELETE", url, status=404)
        self.call("PUT", url + "/problems/lc-9002", status=404)
        self.assertEqual(self.call("GET", "/api/problems")[2]["lists"], [])

    def test_stats(self):
        s = self.call("GET", "/api/stats")
        self.assertEqual(s, {"solved": 0, "total": 4, "streak": 0, "calendar": {}, "by_difficulty": {
            "Easy": {"solved": 0, "total": 1}, "Medium": {"solved": 0, "total": 2},
            "Hard": {"solved": 0, "total": 1}}})
        today = dt.date.today()

        def add(days_ago, verdict="Accepted", pid="lc-9002"):
            sid = self.server.user.add_submission(pid, "sql", "", verdict, 1, 1, 1)
            db = sqlite3.connect(self.db)
            db.execute("UPDATE submissions SET created_at = ? WHERE id = ?",
                       (f"{today - dt.timedelta(days_ago)} 23:59:59", sid))
            db.commit()
            db.close()
        for days_ago in (1, 2, 2, 4, 400):
            add(days_ago)
        s = self.call("GET", "/api/stats")
        self.assertEqual((s["solved"], s["streak"]), (1, 2))    # nothing yet today: still alive
        self.assertEqual(s["by_difficulty"]["Easy"], {"solved": 1, "total": 1})
        self.assertEqual(s["calendar"], {str(today - dt.timedelta(n)): c for n, c in ((1, 1), (2, 2), (4, 1))})
        add(0, "Wrong Answer", "lc-9001")
        s = self.call("GET", "/api/stats")
        self.assertEqual((s["solved"], s["streak"]), (1, 3))

    def test_parallel_requests(self):
        out = []
        threads = [threading.Thread(target=lambda: out.append(self.submit()["verdict"])) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(out, ["Accepted"] * 6)
        self.assertEqual(len(self.call("GET", "/api/submissions/lc-9002")), 6)

    def test_mysql_failure_is_a_503(self):
        import sql_runner
        original = sql_runner.load_mysql_config
        sql_runner.load_mysql_config = lambda: {**original(), "port": 1}
        try:
            self.assertIn("MySQL", self.submit(status=503)["error"])
        finally:
            sql_runner.load_mysql_config = original
        self.assertEqual(self.call("GET", "/api/submissions/lc-9002"), [])


if __name__ == "__main__":
    unittest.main()
