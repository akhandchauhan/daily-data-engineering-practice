"""Column kinds, cell normalisation, comparison and the test loop for SQL and pandas.

Must stay importable without pandas or MySQL: the pandas sandbox loads it too.
"""
import datetime as dt
import math
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import ROUND_HALF_UP, Decimal

ACCEPTED = "Accepted"
WRONG = "Wrong Answer"
RUNTIME_ERROR = "Runtime Error"
TLE = "Time Limit Exceeded"

PANDAS_WORKERS = 4
MAX_PAIRING = 200   # above this many unmatched rows, whole rows are marked as different

_KINDS = {}
for _kind, _names in {
        "int": "INT INTEGER BIGINT SMALLINT TINYINT MEDIUMINT BOOL BOOLEAN YEAR",
        "float": "FLOAT DOUBLE DECIMAL NUMERIC REAL DEC FIXED",
        "date": "DATE", "datetime": "DATETIME TIMESTAMP", "time": "TIME"}.items():
    _KINDS.update(dict.fromkeys(_names.split(), _kind))


def column_kind(sql_type):
    """'int', 'float', 'date', 'datetime', 'time' or 'text' for a MySQL column type."""
    return _KINDS.get(re.match(r"\s*(\w*)", sql_type).group(1).upper(), "text")


# ---------------------------------------------------------------- normalising
_Q9 = Decimal("1e-9")
_Q4 = Decimal("1e-4")


def _number(x):
    if isinstance(x, int):
        return x
    if not math.isfinite(x):
        return None if x != x else ("inf" if x > 0 else "-inf")
    if abs(x) >= 1e15:
        return int(x) if x == int(x) else float(x)
    # Half-up like MySQL's ROUND/AVG; the first step removes binary float noise.
    d = x if isinstance(x, Decimal) else Decimal(repr(x))
    d = d.quantize(_Q9, ROUND_HALF_UP).quantize(_Q4, ROUND_HALF_UP)
    return int(d) if d == d.to_integral_value() else float(d)


def _clock(td):
    secs = td.days * 86400 + td.seconds
    sign, secs = ("-", -secs) if secs < 0 else ("", secs)
    return f"{sign}{secs // 3600:02d}:{secs // 60 % 60:02d}:{secs % 60:02d}"


def normalize(v):
    """Turn any cell (MySQL, pandas, numpy or JSON value) into None/int/float/str."""
    if v is None or type(v).__name__ in ("NAType", "NaTType"):
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, str):
        return str(v)
    if isinstance(v, (int, float, Decimal)):
        return _number(float(v) if isinstance(v, float) else v)
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d" if v.time() == dt.time() else "%Y-%m-%d %H:%M:%S")
    if isinstance(v, dt.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, dt.timedelta):
        return _clock(v)
    if isinstance(v, dt.time):
        return v.strftime("%H:%M:%S")
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).decode("utf-8", "replace")
    if isinstance(v, (set, frozenset)):  # MySQL SET column
        return ",".join(sorted(map(str, v)))
    if hasattr(v, "item") and getattr(v, "ndim", None) == 0:  # numpy scalar
        item = v.item()
        return normalize(item) if type(item) is not type(v) else str(v)
    return str(v)


def normalize_table(columns, rows) -> dict:
    return {"columns": [str(c) for c in columns],
            "rows": [[normalize(v) for v in row] for row in rows]}


# ---------------------------------------------------------------- comparing
def _show(row):
    text = "(" + ", ".join("NULL" if v is None else repr(v) for v in row) + ")"
    return text if len(text) <= 300 else text[:300] + "..."


def _pair_rows(exp, act, ordered):
    """Pairs of row indexes (expected, actual); None on one side = no partner."""
    if ordered:
        n = max(len(exp), len(act))
        return [(i if i < len(exp) else None, i if i < len(act) else None) for i in range(n)]
    waiting = defaultdict(list)
    for i, row in enumerate(exp):
        waiting[row].append(i)
    pairs, extra = [], []
    for j, row in enumerate(act):
        if waiting[row]:
            pairs.append((waiting[row].pop(0), j))
        else:
            extra.append(j)
    missing = sorted(i for left in waiting.values() for i in left)
    if max(len(missing), len(extra)) <= MAX_PAIRING:
        # Pair each unexpected row with the most similar missing one, best matches first.
        scored = sorted((-sum(a == b for a, b in zip(exp[i], act[j])), j, i)
                        for i in missing for j in extra)
        for score, j, i in scored:
            if score and i in missing and j in extra:
                pairs.append((i, j))
                missing.remove(i)
                extra.remove(j)
    return pairs + [(i, None) for i in missing] + [(None, j) for j in extra]


def compare(expected: dict, actual: dict, ordered: bool) -> dict:
    """Returns {ok, message, diff_cells, expected_diff_cells}.

    message describes the first difference. diff_cells are [row, col] positions (from 0) in
    the actual table, expected_diff_cells in the expected table; they differ because
    unordered rows are matched by content and not by position.
    """
    def no(message, cells=(), expected_cells=()):
        return {"ok": False, "message": message, "diff_cells": sorted(cells),
                "expected_diff_cells": sorted(expected_cells)}

    ec, ac = expected["columns"], actual["columns"]
    if len(ec) != len(ac):
        return no(f"Expected {len(ec)} column(s) ({', '.join(ec)}), got {len(ac)} ({', '.join(ac)})")
    for i, (e, a) in enumerate(zip(ec, ac), 1):
        if e.lower() != a.lower():
            return no(f"Column {i} should be named '{e}', got '{a}'")

    exp = [tuple(normalize(v) for v in r) for r in expected["rows"]]
    act = [tuple(normalize(v) for v in r) for r in actual["rows"]]
    wrong = [(i, j) for i, j in _pair_rows(exp, act, ordered)
             if i is None or j is None or exp[i] != act[j]]
    if not wrong:
        return {"ok": True, "message": "", "diff_cells": [], "expected_diff_cells": []}

    cells, expected_cells = [], []
    for i, j in wrong:
        cols = [c for c in range(len(ec)) if i is None or j is None or exp[i][c] != act[j][c]]
        cells += [[j, c] for c in cols if j is not None]
        expected_cells += [[i, c] for c in cols if i is not None]

    counts = "" if len(exp) == len(act) else f" (expected {len(exp)} row(s), got {len(act)})"
    i, j = min(wrong, key=lambda p: (p[1] is None, p[1] if p[1] is not None else p[0]))
    if i is None:
        message = f"Unexpected row {_show(act[j])}"
    elif j is None:
        message = f"Missing row {_show(exp[i])}"
    else:
        message = f"Row {j + 1}: expected {_show(exp[i])}, got {_show(act[j])}"
        if ordered and sorted(map(repr, exp)) == sorted(map(repr, act)):
            message += ". The rows are right but their order is not"
    return no(message + counts, cells, expected_cells)


# ---------------------------------------------------------------- test loop
def _judge_one(test, ordered, r):
    out = {"name": test["name"], "kind": test.get("kind", "custom"), "verdict": r["verdict"],
           "message": r["message"], "line": r.get("line"), "runtime_ms": r["runtime_ms"],
           "stdout": r.get("stdout", ""), "input": test["data"], "actual": r["actual"],
           "expected": test["expected"], "diff_cells": [], "expected_diff_cells": []}
    if r["verdict"] == ACCEPTED:    # so far this only means "it ran"
        diff = compare(test["expected"], r["actual"], ordered)
        if not diff.pop("ok"):
            out.update(diff, verdict=WRONG)
    return out


def run_tests(problem, language, code, tests, stop_on_fail=False, derive=False):
    """Run code on tests (each with `expected`). Returns {verdict, results} in test order.

    derive (pandas only): judge the last printed/evaluated DataFrame when the code does
    not assign `result`, which is how the notebook cells are written.
    """
    tables, ordered = problem["tables"], bool(problem.get("ordered"))
    results = []

    def collect(outcomes):
        for t, r in zip(tests, outcomes):
            results.append(_judge_one(t, ordered, r))
            if stop_on_fail and results[-1]["verdict"] != ACCEPTED:
                break

    if language == "sql":
        from sql_runner import SqlRunner
        with SqlRunner() as runner:
            collect(runner.run(tables, t["data"], code) for t in tests)
    else:
        from pandas_runner import run_pandas
        # Starting Python + pandas dominates, so run a few processes side by side.
        pool = ThreadPoolExecutor(PANDAS_WORKERS)
        try:
            collect(pool.map(lambda t: run_pandas(tables, t["data"], code, derive), tests))
        finally:
            pool.shutdown(cancel_futures=True)
    overall = next((r["verdict"] for r in results if r["verdict"] != ACCEPTED), ACCEPTED)
    return {"verdict": overall, "results": results}
