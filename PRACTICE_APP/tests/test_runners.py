"""Judging real SQL and pandas code on MySQL and in the sandbox, including hostile input."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from helpers import APP, FIXTURES, NoLeftovers, fixture, judge_code, scratch_schemas

import mysql.connector
import sql_runner
from judge import ACCEPTED, RUNTIME_ERROR, TLE, WRONG
from pandas_runner import run_pandas
from sql_runner import SqlRunner

IDS = ("lc-9001", "lc-9002", "lc-9003", "lc-9004")
OTHER_DB = "leetcode_practice"      # exists on this machine and must stay untouchable


class Sql(NoLeftovers, unittest.TestCase):
    def test_accepted(self):
        for pid in IDS:
            out = judge_code(pid, "sql", fixture(pid)["reference_sql"])
            self.assertEqual(out["verdict"], ACCEPTED, out)

    def test_wrong_answer(self):
        code = ("SELECT Department, Employee, Salary FROM (SELECT d.name AS Department, e.name AS Employee,"
                " salary AS Salary, ROW_NUMBER() OVER (PARTITION BY d.id ORDER BY salary DESC) AS r"
                " FROM Employee e JOIN Department d ON d.id = e.departmentId) x WHERE r <= 3")
        out = judge_code("lc-9001", "sql", code, stop_on_fail=True)
        self.assertEqual((out["verdict"], len(out["results"])), (WRONG, 1))
        self.assertTrue(out["results"][0]["message"])
        self.assertTrue(out["results"][0]["expected_diff_cells"])

    def test_nulls(self):
        out = judge_code("lc-9002", "sql", "SELECT name, bonus FROM Employee WHERE bonus < 1000")
        self.assertEqual([r["verdict"] for r in out["results"]], [WRONG, WRONG, ACCEPTED])

    def test_order_matters_only_for_the_ordered_problem(self):
        code = fixture("lc-9003")["reference_sql"].split("ORDER BY")[0] + "ORDER BY product DESC"
        self.assertEqual(judge_code("lc-9003", "sql", code)["verdict"], WRONG)
        code = fixture("lc-9002")["reference_sql"] + " ORDER BY empId DESC"
        self.assertEqual(judge_code("lc-9002", "sql", code)["verdict"], ACCEPTED)

    def test_last_result_set_of_a_script_counts(self):
        code = ("SELECT 1;\nCREATE TEMPORARY TABLE t AS SELECT name, bonus FROM Employee;\n"
                "DELETE FROM t WHERE bonus >= 1000;\nSELECT * FROM t;\nDROP TABLE t; -- done")
        self.assertEqual(judge_code("lc-9002", "sql", code)["verdict"], ACCEPTED)

    def run_one(self, code):
        return judge_code("lc-9002", "sql", code, stop_on_fail=True)["results"][0]

    def test_error_lines(self):
        for code, line in [("-- hi\nSELECT name,\n  bonuss\nFROM Employee", 3),
                           ("SELECT 1;\n\nSELECT name\nFORM Employee WHERE", 4),
                           ("SELECT *\nFROM\n  Nope", 3)]:
            r = self.run_one(code)
            self.assertEqual((r["verdict"], r["line"]), (RUNTIME_ERROR, line), r)
            self.assertNotIn("lc_run_", r["message"])

    def test_comment_without_space_gets_a_hint(self):
        r = self.run_one("--m1\nSELECT 1")
        self.assertEqual((r["verdict"], r["line"]), (RUNTIME_ERROR, 1))
        self.assertIn("space after --", r["message"])

    def test_primary_key_allows_functional_dependence(self):
        p = fixture("lc-9002")
        data, code = p["tests"][0]["data"], "SELECT name, COUNT(*) AS n FROM Employee GROUP BY empId"
        with SqlRunner() as runner:
            self.assertIn("1055", runner.run(p["tables"], data, code)["message"])
            p["tables"][0]["primary_key"] = ["empId"]
            self.assertEqual(runner.run(p["tables"], data, code)["verdict"], ACCEPTED)

    def test_nothing_to_judge(self):
        for code in ("", "-- only a comment", "DELETE FROM Employee"):
            self.assertEqual(self.run_one(code)["verdict"], RUNTIME_ERROR)

    def test_too_many_rows(self):
        r = self.run_one("SET cte_max_recursion_depth = 400000; WITH RECURSIVE n AS (SELECT 1 AS i UNION ALL"
                         " SELECT i + 1 FROM n WHERE i < 300000) SELECT i FROM n")
        self.assertEqual(r["verdict"], RUNTIME_ERROR)
        self.assertIn("more than", r["message"])

    def test_slow_queries_time_out(self):
        big = "information_schema.collations"
        for code in (f"SELECT COUNT(*) FROM {big} a, {big} b, {big} c, {big} d",
                     "SELECT SLEEP(60)",
                     "SET SESSION max_execution_time = 0; SELECT BENCHMARK(100000000000, SHA2('x', 512))",
                     "DO SLEEP(60)"):
            began = time.time()
            r = self.run_one(code)
            self.assertEqual(r["verdict"], TLE, (code, r))
            self.assertLess(time.time() - began, 9)

    def test_other_databases_are_denied(self):
        def tables():
            root_free = sql_runner.connect()
            try:
                with root_free.cursor() as cur:
                    cur.execute("SHOW DATABASES")
                    return [r[0] for r in cur.fetchall()]
            finally:
                root_free.close()
        self.assertNotIn(OTHER_DB, tables())
        for code in (f"DROP DATABASE {OTHER_DB}", "DROP DATABASE mysql", f"USE {OTHER_DB}",
                     f"DROP TABLE {OTHER_DB}.x", "SELECT * FROM mysql.user", "CREATE DATABASE evil",
                     "PREPARE s FROM 'CREATE DATABASE evil'; EXECUTE s",
                     "CREATE USER evil", "GRANT ALL ON *.* TO lc_runner@localhost",
                     "SET GLOBAL max_connections = 1", "SELECT 1 INTO OUTFILE 'x.txt'"):
            r = self.run_one(code)
            self.assertEqual(r["verdict"], RUNTIME_ERROR, (code, r))
        r = self.run_one(f"DROP DATABASE {OTHER_DB}")
        self.assertIn("denied", r["message"].lower())

    def test_dropping_its_own_schema_does_no_harm(self):
        p = fixture("lc-9002")
        with SqlRunner() as runner:
            r = runner.run(p["tables"], p["tests"][0]["data"],
                           "SET @d = DATABASE(); SET @s = CONCAT('DROP DATABASE ', @d);"
                           " PREPARE s FROM @s; EXECUTE s; SELECT 1 AS x")
            self.assertEqual(r["verdict"], ACCEPTED, r)
            r = runner.run(p["tables"], p["tests"][0]["data"], p["reference_sql"])
            self.assertEqual(r["verdict"], ACCEPTED, r)

    def test_open_transaction_and_locks_do_not_block_the_clean_up(self):
        r = self.run_one("LOCK TABLES Employee WRITE; START TRANSACTION; DELETE FROM Employee; SELECT 1 AS x")
        self.assertEqual(r["verdict"], WRONG)

    def test_stale_schemas_are_swept(self):
        old = f"{sql_runner.PREFIX}{int(time.time()) - 3600:08x}_0123456789"
        live = sql_runner.new_schema_name()
        conn = sql_runner.connect()
        try:
            with conn.cursor() as cur:
                cur.execute(f"CREATE DATABASE {old}")
                cur.execute(f"CREATE DATABASE {live}")
                self.assertIn(old, sql_runner.sweep_stale())
                self.assertIn(live, scratch_schemas())
                cur.execute(f"DROP DATABASE {live}")
        finally:
            conn.close()

    def test_mysql_down_is_reported_as_such(self):
        cfg = {**sql_runner.load_mysql_config(), "port": 1}
        with self.assertRaises(mysql.connector.Error):
            sql_runner.connect(cfg)


class Pandas(unittest.TestCase):
    CODE = {
        "lc-9001": fixture("lc-9001")["solutions"]["pandas"][0]["code"].replace("print(df)", "result = df"),
        "lc-9002": "result = employee[~(employee['bonus'] >= 1000)][['name', 'bonus']]",
        "lc-9003": fixture("lc-9003")["solutions"]["pandas"][0]["code"].replace("print(", "result = ("),
        "lc-9004": fixture("lc-9004")["solutions"]["pandas"][0]["code"].replace("print(", "result = ("),
    }

    def run_one(self, code, **kw):
        return judge_code("lc-9002", "pandas", code, stop_on_fail=True, **kw)["results"][0]

    def test_accepted(self):
        for pid, code in self.CODE.items():
            out = judge_code(pid, "pandas", code)
            self.assertEqual(out["verdict"], ACCEPTED, out)

    def test_column_types(self):
        r = judge_code("lc-9004", "pandas", "print(logins.dtypes.astype(str).tolist())\nresult = logins")
        self.assertIn("'int64', 'datetime64", r["results"][0]["stdout"])
        r = self.run_one("print(employee.dtypes.astype(str).tolist())\nresult = employee")
        self.assertIn("['int64', 'object', 'float64']", r["stdout"])

    def test_empty_and_null_dates_have_the_same_dtype_as_filled_ones(self):
        tables = [{"sql_name": n, "py_name": n, "columns": [{"name": "d", "type": "DATE"}]}
                  for n in ("full", "empty", "nulls")]
        r = run_pandas(tables, {"full": [["2020-01-01"]], "nulls": [[None]]},
                       "result = pd.DataFrame({'t': [str(x.d.dtype) for x in (full, empty, nulls)]})")
        self.assertEqual(r["actual"]["rows"], [["datetime64[us]"]] * 3, r)

    def test_wrong_answer_and_stdout(self):
        r = self.run_one("print('hello')\nresult = employee[['name', 'bonus']]")
        self.assertEqual((r["verdict"], r["stdout"]), (WRONG, "hello\n"))
        self.assertEqual(r["diff_cells"], [[2, 0], [2, 1]])

    def test_series_becomes_a_frame(self):
        r = self.run_one("result = employee['name']")
        self.assertEqual(r["actual"]["columns"], ["name"])

    def test_errors_have_lines(self):
        for code, line, part in [
                ("x = 1\n\nresult = employee['nope']", 3, "KeyError"),
                ("x = 1\nreturn pd.DataFrame('a':[1])", 2, "SyntaxError"),
                ("def f():\n    return 1 / 0\nresult = f()", 2, "ZeroDivisionError"),
                ("import sys\nsys.exit(3)", 2, "SystemExit")]:
            r = self.run_one(code)
            self.assertEqual((r["verdict"], r["line"]), (RUNTIME_ERROR, line), r)
            self.assertIn(part, r["message"])

    def test_missing_result(self):
        for code in ("", "result = ...", "result = 5", "print(employee)"):
            r = self.run_one(code)
            self.assertEqual(r["verdict"], RUNTIME_ERROR)
            self.assertIn("`result`", r["message"])

    def test_hard_exit(self):
        r = self.run_one("import os\nos._exit(7)")
        self.assertEqual(r["verdict"], RUNTIME_ERROR)
        self.assertIn("code 7", r["message"])

    def test_no_secrets_in_the_environment(self):
        import os
        os.environ["MYSQL_PWD"] = "dummy"
        try:
            r = self.run_one("import os\nprint('MYSQL_PWD' in os.environ)\nresult = employee")
        finally:
            del os.environ["MYSQL_PWD"]
        self.assertEqual(r["stdout"], "False\n")

    def test_infinite_loop_times_out(self):
        began = time.time()
        r = self.run_one("print('start')\nwhile True:\n    pass")
        self.assertEqual((r["verdict"], r["stdout"]), (TLE, "start\n"))
        self.assertLess(time.time() - began, 20)

    def test_derive_from_notebook_code(self):
        good = "employee[~(employee['bonus'] >= 1000)][['name', 'bonus']]"
        for code in (f"df = {good}\nprint(df)", good, f"print(employee)\nprint({good})",
                     f"df = {good}\ndf\nprint('done')", f"df = {good}", f"def f(employee):\n    return {good}"):
            self.assertEqual(self.run_one(code, derive=True)["verdict"], ACCEPTED, code)


class Tools(NoLeftovers, unittest.TestCase):
    def tool(self, name, *args):
        return subprocess.run([sys.executable, str(APP / "tools" / name), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_build_expected(self):
        with tempfile.TemporaryDirectory() as tmp:
            import json
            path = Path(tmp) / "lc-9002.json"
            p = fixture("lc-9002")
            want = [t["expected"] for t in fixture("lc-9002")["tests"]]
            p["tests"][0]["expected"] = None
            p["tests"][1]["expected"]["rows"] = []
            path.write_text(json.dumps(p), encoding="utf-8")
            before = path.read_bytes()
            r = self.tool("build_expected.py", "--check", "--dir", tmp, "lc-9002")
            self.assertEqual((r.returncode, path.read_bytes()), (1, before), r.stdout)
            self.assertIn("1 without expected, 1 different", r.stdout)
            r = self.tool("build_expected.py", "--dir", tmp, "lc-9002")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            now = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual([t["expected"] for t in now["tests"]], want)

            now["reference_sql"] = "SELECT nope FROM Employee"
            path.write_text(json.dumps(now), encoding="utf-8")
            before = path.read_bytes()
            r = self.tool("build_expected.py", "--all", "--dir", tmp)
            self.assertEqual((r.returncode, path.read_bytes()), (1, before))
            self.assertIn("ERROR", r.stdout)

    def test_fixtures_are_up_to_date(self):
        r = self.tool("build_expected.py", "--all", "--check", "--dir", str(FIXTURES))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_check_problem(self):
        r = self.tool("check_problem.py", "--all", "--jobs", "2", "--dir", str(FIXTURES))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)      # 'm2 wrong' is wrong on purpose
        self.assertIn("lc-9001 pandas m2: Accepted (3/3 tests)", r.stdout)
        self.assertIn("lc-9004 sql m2 wrong: Wrong Answer (0/2 tests)", r.stdout)
        self.assertEqual(r.stdout.count("Accepted"), 9, r.stdout)


if __name__ == "__main__":
    unittest.main()
