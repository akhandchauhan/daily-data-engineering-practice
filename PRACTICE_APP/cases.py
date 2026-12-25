"""Validate the user's custom test cases and compute their expected results."""
import datetime as dt
import math
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from judge import ACCEPTED, column_kind

MAX_CASES = 8
MAX_CASE_ROWS = 500
INT_BITS = {"TINYINT": 8, "SMALLINT": 16, "MEDIUMINT": 24, "BIGINT": 64}


class CaseError(ValueError):
    """The case cannot be used; the message is shown to the user."""


def _cell(value, sql_type):
    """The value in the form problem files use, or ValueError with a short reason."""
    if value is None:
        return None
    if isinstance(value, bool):
        value = int(value)
    if not isinstance(value, (int, float, str)):
        raise ValueError("must be text, a number or NULL")
    kind = column_kind(sql_type)
    text = str(value).strip()
    base = re.match(r"\s*(\w*)", sql_type).group(1).upper()

    if kind == "int":
        try:
            d = Decimal(text)
            if d != d.to_integral_value():
                raise InvalidOperation
        except InvalidOperation:
            raise ValueError(f"{value!r} is not a whole number") from None
        bits = INT_BITS.get(base, 32)
        low, high = -(1 << bits - 1), (1 << bits - 1) - 1
        if "UNSIGNED" in sql_type.upper() and bits < 64:
            low, high = 0, (1 << bits) - 1
        if not low <= d <= high:
            raise ValueError(f"{text} is out of range for {sql_type}")
        return int(d)
    if kind == "float":
        try:
            d = Decimal(text)
        except InvalidOperation:
            d = Decimal("NaN")
        if not d.is_finite() or not math.isfinite(float(d)):
            raise ValueError(f"{value!r} is not a number")
        m = re.match(r"\s*(?:DEC\w*|NUMERIC|FIXED)\s*(?:\(\s*\d+\s*(?:,\s*(\d+)\s*)?\))?", sql_type, re.I)
        if m:   # MySQL rounds to the column's scale, pandas must see the same number
            d = d.quantize(Decimal(1).scaleb(-int(m.group(1) or 0)), ROUND_HALF_UP)
        return int(d) if d == d.to_integral_value() else float(d)
    if kind == "date":
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
                raise ValueError
            return dt.date.fromisoformat(text).isoformat()
        except ValueError:
            raise ValueError(f"{value!r} is not a date (YYYY-MM-DD)") from None
    if kind == "datetime":
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?", text):
                raise ValueError
            return dt.datetime.fromisoformat(text).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ValueError(f"{value!r} is not a date and time (YYYY-MM-DD HH:MM:SS)") from None
    if kind == "time":
        if not re.fullmatch(r"\d{2,3}:[0-5]\d(:[0-5]\d)?", text):
            raise ValueError(f"{value!r} is not a time (HH:MM:SS)")
        return text if text.count(":") == 2 else text + ":00"

    value = str(value)
    if base == "ENUM":
        options = [o.replace("''", "'") for o in re.findall(r"'((?:[^']|'')*)'", sql_type)]
        match = next((o for o in options if o.lower() == value.lower()), None)
        if match is None:
            raise ValueError(f"{value!r} is not one of {', '.join(options)}")
        return match
    m = re.match(r"\s*(?:VAR)?CHAR\s*\(\s*(\d+)\s*\)", sql_type, re.I)
    if m and len(value) > int(m.group(1)):
        raise ValueError(f"the text is longer than {m.group(1)} characters")
    return value


def clean_data(tables, data, label):
    """One case {sql_name: rows} in canonical form, or CaseError."""
    if not isinstance(data, dict):
        raise CaseError(f"{label}: must be an object of tables")
    names = [t["sql_name"] for t in tables]
    unknown = [k for k in data if k not in names]
    if unknown:
        raise CaseError(f"{label}: unknown table {unknown[0]!r} (this problem has {', '.join(names)})")
    out = {}
    for t in tables:
        name, cols = t["sql_name"], t["columns"]
        if name not in data:
            raise CaseError(f"{label}: table {name} is missing")
        rows = data[name]
        if not isinstance(rows, list):
            raise CaseError(f"{label}, table {name}: rows must be a list")
        if len(rows) > MAX_CASE_ROWS:
            raise CaseError(f"{label}, table {name}: at most {MAX_CASE_ROWS} rows")
        out[name] = []
        for i, row in enumerate(rows, 1):
            if not isinstance(row, list) or len(row) != len(cols):
                raise CaseError(f"{label}, table {name}, row {i}: needs {len(cols)} values")
            clean = []
            for value, c in zip(row, cols):
                try:
                    clean.append(_cell(value, c["type"]))
                except ValueError as e:
                    raise CaseError(f"{label}, table {name}, row {i}, column {c['name']}: {e}") from None
            out[name].append(clean)
    return out


def build_custom_tests(problem, cases):
    """Turn cases from the browser into tests with `expected` from reference_sql."""
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise CaseError(f"cases must be a list of 1 to {MAX_CASES} cases")
    tables = problem["tables"]
    tests = [{"name": f"Case {i}", "kind": "custom", "data": clean_data(tables, c, f"Case {i}")}
             for i, c in enumerate(cases, 1)]

    known = []  # an unchanged sample needs no query
    for t in problem["tests"]:
        try:
            if t.get("expected") is not None:
                known.append((clean_data(tables, t["data"], ""), t["expected"]))
        except CaseError:
            pass
    todo = []
    for test in tests:
        test["expected"] = next((e for d, e in known if d == test["data"]), None)
        if test["expected"] is None:
            todo.append(test)
    if not todo:
        return tests

    if not problem.get("reference_sql"):
        raise CaseError("This problem has no reference solution, so only the sample can be run")
    from sql_runner import SqlRunner
    with SqlRunner() as runner:
        for test in todo:
            r = runner.run(tables, test["data"], problem["reference_sql"])
            if r["verdict"] != ACCEPTED:
                raise CaseError(f"{test['name']}: no expected result for this input. {r['message']}")
            test["expected"] = r["actual"]
    return tests
