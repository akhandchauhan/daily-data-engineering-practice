"""Run a SQL script against one test inside a throw-away schema, as lc_runner."""
import re
import secrets
import threading
import time

import mysql.connector

from config import load_mysql_config
from judge import ACCEPTED, RUNTIME_ERROR, TLE, normalize_table

PREFIX = "lc_run_"
TIME_LIMIT_S = 5.0
KILL_AFTER_S = TIME_LIMIT_S + 0.5   # backstop for what MAX_EXECUTION_TIME ignores
MAX_ROWS = 100_000
STALE_AFTER_S = 120
ER_QUERY_TIMEOUT = 3024


def connect(cfg=None, **extra):
    return mysql.connector.connect(
        **(cfg or load_mysql_config()), autocommit=True, connection_timeout=10,
        charset="utf8mb4", collation="utf8mb4_0900_ai_ci", allow_local_infile=False, **extra)


def quote(name):
    return "`" + name.replace("`", "``") + "`"


# ---------------------------------------------------------------- script parsing
_COMMENT = r"--(?=\s|$)[^\n]*|\#[^\n]*|/\*(?!!).*?(?:\*/|\Z)"
_TOKEN = re.compile(rf"""
    (?P<comment>{_COMMENT})
  | (?P<quoted>'(?:[^'\\]|\\.|'')*'|"(?:[^"\\]|\\.|"")*"|`(?:[^`]|``)*`)
""", re.X | re.S)
_LEADING = re.compile(rf"(?:\s|{_COMMENT})*", re.X | re.S)
_DELIMITER = re.compile(r"[ \t]*DELIMITER[ \t]+(\S+)[^\n]*(?:\n|\Z)", re.I)


def split_statements(script):
    """[(first line number, statement)], split on `;` outside strings and comments.

    Leading comments are removed and comment-only pieces dropped. Understands the mysql
    client's DELIMITER lines.
    """
    out, start, i, delim, has_code = [], 0, 0, ";", False
    n = len(script)

    def flush(end):
        if has_code:
            begin = _LEADING.match(script, start, end).end()
            out.append((script.count("\n", 0, begin) + 1, script[begin:end].rstrip()))

    while i < n:
        if not has_code and (i == 0 or script[i - 1] == "\n"):
            m = _DELIMITER.match(script, i)
            if m:
                delim, i = m.group(1), m.end()
                start = i
                continue
        if script.startswith(delim, i):
            flush(i)
            i += len(delim)
            start, has_code = i, False
            continue
        m = _TOKEN.match(script, i)
        if m:
            has_code = has_code or m.lastgroup == "quoted"
            i = m.end()
            continue
        has_code = has_code or not script[i].isspace()
        i += 1
    flush(n)
    return out


def locate_error(message, first_line, statement):
    """(message, line), both relative to the user's whole script."""
    m = re.search(r" at line (\d+)$", message)
    if m:
        if re.search(r"near '--\S", message):
            message = "Write a space after -- to start a comment. " + message
            m = re.search(r" at line (\d+)$", message)
        line = first_line + int(m.group(1)) - 1
        return f"{message[:m.start()]} at line {line}", line
    m = re.search(r"(?:Unknown column|Table|FUNCTION|Unknown table) '?([^' ]+)'?", message)
    if m:   # point at the first use of the name instead of the start of the statement
        found = re.search(rf"(?<!\w){re.escape(m.group(1))}(?!\w)", statement, re.I)
        if found:
            return message, first_line + statement.count("\n", 0, found.start())
    return message, first_line


# ---------------------------------------------------------------- scratch schemas
def new_schema_name():
    """lc_run_<hex time>_<random>: the time lets sweep_stale recognise leftovers."""
    return f"{PREFIX}{int(time.time()):08x}_{secrets.token_hex(5)}"


def list_scratch_schemas(conn):
    with conn.cursor() as cur:
        cur.execute(r"SHOW DATABASES LIKE 'lc\_run\_%'")
        return [r[0] for r in cur.fetchall()]


def sweep_stale():
    """Drop scratch schemas left behind by a killed process. Returns their names."""
    conn, dropped = connect(), []
    try:
        for name in list_scratch_schemas(conn):
            m = re.fullmatch(PREFIX + r"([0-9a-f]{8})_[0-9a-f]{10}", name)
            if m and time.time() - int(m.group(1), 16) < STALE_AFTER_S:
                continue    # may belong to a running process
            with conn.cursor() as cur:
                cur.execute(f"DROP DATABASE IF EXISTS {quote(name)}")
            dropped.append(name)
    finally:
        conn.close()
    return dropped


# ---------------------------------------------------------------- running
class SetupError(RuntimeError):
    """The test's tables or data are broken, not the user's query."""


class SqlRunner:
    """One housekeeping connection; every run gets its own schema and session."""

    def __init__(self):
        self.cfg = load_mysql_config()
        self.admin = connect(self.cfg)
        self._exec("SET SESSION lock_wait_timeout = 20")

    def close(self):
        self.admin.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _exec(self, sql, params=None):
        with self.admin.cursor() as cur:
            cur.executemany(sql, params) if params else cur.execute(sql)

    def _load(self, schema, tables, data):
        for t in tables:
            cols = t["columns"]
            name = f"{quote(schema)}.{quote(t['sql_name'])}"
            ddl = ", ".join(f"{quote(c['name'])} {c['type']}" for c in cols)
            if t.get("primary_key"):    # optional; lets GROUP BY use functional dependence
                ddl += f", PRIMARY KEY ({', '.join(map(quote, t['primary_key']))})"
            try:
                self._exec(f"CREATE TABLE {name} ({ddl})")
                rows = [tuple(r) for r in data.get(t["sql_name"], [])]
                if rows:
                    marks = ", ".join(["%s"] * len(cols))
                    self._exec(f"INSERT INTO {name} VALUES ({marks})", rows)
            except (mysql.connector.Error, ValueError, TypeError) as e:
                raise SetupError(f"Table {t['sql_name']} could not be loaded: "
                                 f"{str(e).replace(schema + '.', '')}") from e

    def run(self, tables, data, script):
        """{verdict, message, line, runtime_ms, actual}; Accepted = it ran, not yet judged."""
        schema = new_schema_name()
        try:
            self._exec(f"CREATE DATABASE {quote(schema)}")
            self._load(schema, tables, data)
            return self._run_script(schema, script)
        except SetupError as e:
            return _result(RUNTIME_ERROR, str(e))
        finally:
            self.admin.ping(reconnect=True, attempts=2)
            self._exec(f"DROP DATABASE IF EXISTS {quote(schema)}")

    def _run_script(self, schema, script):
        statements = split_statements(script)
        if not statements:
            return _result(RUNTIME_ERROR, "There is no SQL statement to run")
        for line, s in statements:
            if re.match(r"CREATE\s+(DATABASE|SCHEMA)\b", s, re.I):
                return _result(RUNTIME_ERROR, "CREATE DATABASE is not allowed: the tables "
                               "already exist in a temporary schema", line=line)

        conn = connect(self.cfg, database=schema)
        conn_id = conn.connection_id
        timed_out = threading.Event()

        def kill():
            timed_out.set()
            try:
                self._exec(f"KILL {int(conn_id)}")
            except mysql.connector.Error:
                pass    # it finished in the meantime

        watchdog = threading.Timer(KILL_AFTER_S, kill)
        watchdog.daemon = True
        last = errno = message = line = None
        began = time.perf_counter()
        try:
            cur = conn.cursor()
            cur.execute(f"SET SESSION max_execution_time = {int(TIME_LIMIT_S * 1000)}")
            began = time.perf_counter()
            watchdog.start()
            for line, s in statements:
                cur.execute(s)
                while True:
                    if cur.description:
                        columns = [d[0] for d in cur.description]
                        rows = cur.fetchmany(MAX_ROWS + 1)
                        if len(rows) > MAX_ROWS:
                            raise ValueError(f"The query returned more than {MAX_ROWS} rows")
                        last = (columns, rows)
                    if not cur.nextset():
                        break
        except mysql.connector.Error as e:
            errno = e.errno
            message, line = locate_error((e.msg or str(e)).replace(schema + ".", ""), line or 1, s)
            if errno and errno > 0 and e.sqlstate:
                message = f"{errno} ({e.sqlstate}): {message}"
        except ValueError as e:     # too many rows, or a value the driver cannot decode
            message = str(e)
        finally:
            elapsed = time.perf_counter() - began
            watchdog.cancel()
            if watchdog.ident:
                watchdog.join()     # never leave a KILL racing with the clean-up
            if message is not None and not timed_out.is_set():
                try:    # because close() would first read all pending rows
                    self._exec(f"KILL {int(conn_id)}")
                except mysql.connector.Error:
                    pass
            try:
                conn.close()
            except mysql.connector.Error:
                pass

        ms = round(elapsed * 1000)
        # SLEEP() returns normally when interrupted, so the clock decides as well.
        if timed_out.is_set() or elapsed >= TIME_LIMIT_S - 0.05 or errno == ER_QUERY_TIMEOUT:
            return _result(TLE, f"Stopped after {TIME_LIMIT_S:g} s", ms)
        if message is not None:
            return _result(RUNTIME_ERROR, message, ms, line=line)
        if last is None:
            return _result(RUNTIME_ERROR, "No statement returned rows: end with a SELECT", ms)
        return _result(ACCEPTED, "", ms, normalize_table(*last))


def _result(verdict, message, ms=0, actual=None, line=None):
    return {"verdict": verdict, "message": message, "line": line, "runtime_ms": ms, "actual": actual}
