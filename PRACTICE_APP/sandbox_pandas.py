"""Child process: reads a JSON job on stdin, runs the user's pandas code, writes JSON to stdout.

Started as `python -I sandbox_pandas.py` by pandas_runner.py. It isolates crashes and
endless loops; it is not a security boundary against hostile Python code.
"""
import ast
import importlib.util
import io
import json
import os
import sys
import threading
import time
import traceback

import numpy as np
import pandas as pd

MAX_ROWS = 100_000
MAX_STDOUT = 20_000

_spec = importlib.util.spec_from_file_location(
    "judge", os.path.join(os.path.dirname(os.path.abspath(__file__)), "judge.py"))
judge = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(judge)

_real_stdout = sys.stdout.buffer
_send_lock = threading.Lock()


def send(verdict, message="", ms=0, actual=None, stdout="", line=None):
    """Write the one and only answer, then leave without waiting for user threads."""
    _send_lock.acquire()    # never released: the first answer wins
    if len(stdout) > MAX_STDOUT:
        stdout = stdout[:MAX_STDOUT] + "\n... output cut"
    _real_stdout.write(json.dumps({
        "verdict": verdict, "message": message, "line": line, "runtime_ms": ms,
        "actual": actual, "stdout": stdout}).encode())
    _real_stdout.flush()
    os._exit(0)


def build_frame(table, rows):
    cols = {}
    for i, c in enumerate(table["columns"]):
        kind = judge.column_kind(c["type"])
        vals = [r[i] for r in rows]
        if kind == "int":
            vals = [None if v is None else int(v) for v in vals]
            cols[i] = pd.Series(vals, dtype="float64" if None in vals else "int64")
        elif kind == "float":
            cols[i] = pd.Series([np.nan if v is None else float(v) for v in vals], dtype="float64")
        elif kind in ("date", "datetime"):
            dates = pd.to_datetime(pd.Series(vals, dtype=object), format="ISO8601")
            cols[i] = dates.astype("datetime64[us]")  # empty or all-NULL would be [s]
        else:
            cols[i] = pd.Series(vals, dtype=object)
    df = pd.DataFrame(cols)
    df.columns = [c["name"] for c in table["columns"]]
    return df


def describe_error(exc):
    """(message, line), with the line counted in the user's own code."""
    message = "".join(traceback.format_exception_only(exc)).strip()
    if isinstance(exc, SyntaxError) and exc.filename == "<solution>":
        return message.replace('File "<solution>", line', "Line"), exc.lineno
    lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == "<solution>"]
    return message, lines[-1] if lines else None


def run_derived(code, env):
    """Run notebook-style code; return the last printed or evaluated DataFrame/Series."""
    seen = []

    def record(*values):
        seen.extend(v.copy() for v in values if isinstance(v, (pd.DataFrame, pd.Series)))

    def print_(*args, **kw):
        record(*args)
        print(*args, **kw)

    env["print"] = env["display"] = print_
    tree = ast.parse(code, "<solution>")
    for node in tree.body:
        if isinstance(node, ast.Expr):
            record(eval(compile(ast.Expression(node.value), "<solution>", "eval"), env))
        else:
            exec(compile(ast.Module([node], []), "<solution>", "exec"), env)
    if seen:
        return seen[-1]
    # A cell that ends in `df = ...` and never shows it (it may have used `result` on the way).
    last = tree.body[-1] if tree.body else None
    if isinstance(last, ast.Assign) and isinstance(last.targets[0], ast.Name):
        value = env[last.targets[0].id]
        if isinstance(value, (pd.DataFrame, pd.Series)):
            return value
    if "result" in env:
        return env["result"]
    # LeetCode-style cell: only a function whose parameters are the input tables.
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if funcs:
        params = [a.arg for a in funcs[-1].args.args]
        if params and all(p in env for p in params):
            return env[funcs[-1].name](*(env[p] for p in params))
    return None


def main():
    job = json.loads(sys.stdin.buffer.read())
    out = io.StringIO()
    limit = job["time_limit"]
    try:
        frames = {t["py_name"]: build_frame(t, job["data"].get(t["sql_name"], []))
                  for t in job["tables"]}
    except Exception as e:
        send(judge.RUNTIME_ERROR, f"The input tables could not be built: {describe_error(e)[0]}")

    sys.stdout = sys.stderr = out
    env = {"__name__": "__main__", "pd": pd, "np": np, **frames}
    watchdog = threading.Timer(limit, lambda: send(
        judge.TLE, f"Stopped after {limit:g} s", round(limit * 1000), None, out.getvalue()))
    watchdog.daemon = True
    began = time.perf_counter()
    watchdog.start()

    def fail(message, line=None):
        took = round((time.perf_counter() - began) * 1000)
        send(judge.RUNTIME_ERROR, message, took, None, out.getvalue(), line)

    try:
        if job["derive"]:
            result = run_derived(job["code"], env)
        else:
            exec(compile(job["code"], "<solution>", "exec"), env)
            result = env.get("result")
        took = round((time.perf_counter() - began) * 1000)
        if isinstance(result, pd.Series):
            result = result.to_frame()
        if not isinstance(result, pd.DataFrame):
            if job["derive"]:
                fail("No DataFrame or Series was printed or evaluated")
            what = "nothing" if result is None or result is ... else type(result).__name__
            fail(f"Assign the answer DataFrame to `result` (found {what})")
        if len(result) > MAX_ROWS:
            fail(f"The result has more than {MAX_ROWS} rows")
        table = judge.normalize_table(result.columns, result.itertuples(index=False, name=None))
    except BaseException as e:   # SystemExit and KeyboardInterrupt from user code too
        fail(*describe_error(e))
    send(judge.ACCEPTED, "", took, table, out.getvalue())


main()
