"""Build PRACTICE_APP/problems/*.json and IMPORT_REPORT.md from the repo's solution files.

Usage (root password only through the environment, never stored):
    MYSQL_PWD=... python PRACTICE_APP/tools/import_problems.py            # import everything
    MYSQL_PWD=... python PRACTICE_APP/tools/import_problems.py 1369 A023  # only these (no report)
    python PRACTICE_APP/tools/import_problems.py --validate               # only validate the JSONs

Rerunnable: every test whose kind is not "sample" is carried over from the existing JSON.
Hand-made corrections live next to this file: import_overrides.json (order flags, statement fixes, which
method to use as reference, ...) and import_references.sql (reference queries written by the importer).
The .sql/.ipynb files are only read. All DDL runs in the scratch schema lc_import_tmp.
"""
import ast
import builtins
import collections
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
REPO = APP.parent
OUT = APP / "problems"
SCRATCH = "lc_import_tmp"
OVERRIDES = json.loads((APP / "tools" / "import_overrides.json").read_text(encoding="utf-8"))



def load_references():
    """import_references.sql: blocks headed "-- @<problem> <why>"."""
    f = APP / "tools" / "import_references.sql"
    if f.exists():
        for m in re.finditer(r"(?ms)^-- @(\w+)[ \t]*(.*?)\n(.*?)(?=^-- @|\Z)", f.read_text(encoding="utf-8")):
            OVERRIDES.setdefault(m[1], {}).update(reference_sql=m[3].strip().rstrip(";"), why=m[2].strip())


load_references()

SKIP = {
    "2205": "stored function with parameters (CREATE FUNCTION getUserIDs); the app judges a single result set",
    "2230": "stored procedure with parameters (CREATE PROCEDURE getUserIDs); the app judges a single result set",
}
BAD = re.compile(r"(?i)wrong|not working|not correct|incorrect|not always correct|dont (evaluate|consider)|"
                 r"error here|\bmisses\b|\bfails\b|\bBUG\b|cant handle|not sufficient|not \"?excluded")
MONTH = r"[A-Za-z]+"


# ---------------------------------------------------------------- mysql
class SqlError(Exception):
    pass


def mysql(sql, db=SCRATCH, xml=True):
    cmd = ["mysql", "-uroot", "-h127.0.0.1", "-P3306", "--default-character-set=utf8mb4", "--local-infile=0"]
    if xml:
        cmd.append("--xml")
    if db:
        cmd += ["-D", db]
    p = subprocess.run(cmd, input=sql.encode("utf-8"), capture_output=True, timeout=60)
    if p.returncode:
        raise SqlError(p.stderr.decode("utf-8", "replace").strip())
    return p.stdout.decode("utf-8")


def rowsets(xml_text):
    out = []
    for part in xml_text.split('<?xml version="1.0"?>'):
        if not part.strip():
            continue
        rows = []
        for r in ET.fromstring(part.strip()).iter("row"):
            rows.append([(f.get("name"),
                          None if f.get("{http://www.w3.org/2001/XMLSchema-instance}nil") == "true" else (f.text or ""))
                         for f in r.iter("field")])
        out.append(rows)
    return out


def reset_scratch():
    mysql(f"DROP DATABASE IF EXISTS {SCRATCH}; CREATE DATABASE {SCRATCH} CHARACTER SET utf8mb4;", db=None, xml=False)


def drop_scratch():
    mysql(f"DROP DATABASE IF EXISTS {SCRATCH};", db=None, xml=False)


NUM_T = {"tinyint", "smallint", "mediumint", "int", "bigint", "float", "double", "decimal", "year"}


def typed(v, dtype):
    if v is None:
        return None
    if dtype in NUM_T:
        f = float(v)
        return int(v) if re.fullmatch(r"-?\d+", v) else (int(f) if f.is_integer() else f)
    if dtype in ("datetime", "timestamp"):
        return re.sub(r"\.0+$", "", v)
    return v


READ_ONLY = "SET SESSION max_execution_time=20000; SET SESSION cte_max_recursion_depth=10000; START TRANSACTION READ ONLY;\n"


def run_query(q):
    """Run one SELECT/WITH in the scratch schema -> (columns, types, rows)."""
    check_select(q)
    q = q.rstrip().rstrip(";")
    sets = rowsets(mysql(READ_ONLY + q + "\n;"))
    rows = sets[-1] if sets else []
    mysql(f"DROP TABLE IF EXISTS _r; CREATE TABLE _r SELECT * FROM (\n{q}\n) _q LIMIT 0;", xml=False)
    cols = describe("_r")
    mysql("DROP TABLE _r;", xml=False)
    kinds = [c["data_type"] for c in cols]
    return [c["name"] for c in cols], kinds, [[typed(v, k) for (_, v), k in zip(r, kinds)] for r in rows]


def describe(table):
    rs = rowsets(mysql(
        "SELECT COLUMN_NAME n, COLUMN_TYPE t, DATA_TYPE d FROM information_schema.COLUMNS "
        f"WHERE TABLE_SCHEMA='{SCRATCH}' AND TABLE_NAME='{table.lower()}' ORDER BY ORDINAL_POSITION;"))[0]
    return [{"name": r[0][1], "type": nice_type(r[1][1]), "data_type": r[2][1]} for r in rs]


def primary_key(table):
    rs = rowsets(mysql(
        "SELECT COLUMN_NAME n, SUB_PART p FROM information_schema.STATISTICS "
        f"WHERE TABLE_SCHEMA='{SCRATCH}' AND TABLE_NAME='{table.lower()}' AND INDEX_NAME='PRIMARY' ORDER BY SEQ_IN_INDEX;"))[0]
    return [] if any(r[1][1] is not None for r in rs) else [r[0][1] for r in rs]


def nice_type(t):
    m = re.match(r"(\w+)(.*)", t, re.S)
    return m[1].upper() + re.sub(r" unsigned| zerofill", lambda x: x[0].upper(), m[2])


# ---------------------------------------------------------------- SQL text
def lex(text):
    """Yield (kind, start, end), kind in code/comment/string, covering the text."""
    i, n, st = 0, len(text), 0
    while i < n:
        c = text[i]
        two = text[i:i + 2]
        if (two == "--" and (i + 2 >= n or text[i + 2] in " \t\r\n-" or text[:i].rsplit("\n", 1)[-1].strip() == "")) or c == "#":
            j = text.find("\n", i)
            j = n if j < 0 else j
            kind = "comment"
        elif two == "/*":
            j = text.find("*/", i)
            j = n if j < 0 else j + 2
            kind = "comment"
        elif c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" and c != "`" else 1
            j = min(j + 1, n)
            kind = "string"
        else:
            i += 1
            continue
        if st < i:
            yield "code", st, i
        yield kind, i, j
        i = st = j
    if st < n:
        yield "code", st, n


def strip_comments(text):
    out = "".join(" " if k == "comment" else text[a:b] for k, a, b in lex(text))
    return "\n".join(l.rstrip() for l in out.splitlines() if l.strip()).strip()


def space_comments(text):
    """"--m3" -> "-- m3": MySQL only takes "--" as a comment when whitespace follows."""
    return "".join(re.sub(r"^--(?=\S)", "-- ", text[a:b]) if k == "comment" else text[a:b] for k, a, b in lex(text))


def blank_strings(text):
    return "".join("''" if k == "string" and text[a] != "`" else " " if k == "comment" else text[a:b]
                   for k, a, b in lex(text))


def statements(text):
    out, st = [], 0
    for k, a, b in list(lex(text)):
        if k == "code":
            for m in re.finditer(";", text[a:b]):
                out.append(text[st:a + m.start()])
                st = a + m.end()
    out.append(text[st:])
    return [s.strip() for s in out if strip_comments(s)]


def setup_statement(s):
    """Return a safe version of one DDL/INSERT statement, or None if it must not run."""
    code = strip_comments(s)
    bare = blank_strings(code)
    m = re.match(r"(?is)(create\s+table(?:\s+if\s+not\s+exists)?|insert\s+(?:ignore\s+)?into|drop\s+table(?:\s+if\s+exists)?|"
                 r"truncate(?:\s+table)?|alter\s+table|update|set)\s+(.*)", bare)
    if not m:
        return None
    verb = m[1].split()[0].lower()
    if verb == "set":
        return code if re.match(r"@\w", m[2]) and "@@" not in m[2] else None
    if re.search(r"(?i)\b(select|into\s+outfile|infile|data\s+directory|tablespace)\b", bare):
        return None
    if re.search(r"[\w`]\s*\.\s*[A-Za-z_`]", bare):      # any qualified name
        return None
    if verb == "drop":
        return re.sub(r"(?i)^drop\s+table\s+(if\s+exists\s+)?", "DROP TABLE IF EXISTS ", code)
    return code


def target(s):
    m = re.match(r"(?is)(?:create\s+table(?:\s+if\s+not\s+exists)?|insert\s+(?:ignore\s+)?into|truncate(?:\s+table)?)\s+`?(\w+)", s)
    return m[1] if m else None


def check_select(q):
    bare = blank_strings(strip_comments(q))
    if not re.match(r"(?is)\s*[( ]*(with|select)\b", bare):
        raise SqlError("not a SELECT/WITH statement")
    if ";" in bare.rstrip().rstrip(";"):
        raise SqlError("more than one statement")
    if re.search(r"(?i)\b(outfile|dumpfile|load_file|into\s+@|delete|sleep|benchmark)\b|@@", bare):
        raise SqlError("statement refused")


# ---------------------------------------------------------------- statement text and ASCII tables
def unmark(line):
    s = line.rstrip()
    s = re.sub(r"^\s*(?:#+\s?)*", "", s) if s.lstrip().startswith("#") else s
    s = re.sub(r"^\s*-{2,3}(?!-)\s?", "", s) if re.match(r"\s*-{2,3}(?!-)", s) else s
    return s.rstrip()


IS_TAB = re.compile(r"^\s*(\||\+[-=+]{2}|\+\+$)")


def tidy_table(block):
    """Cut notes written to the right of a table; redraw borders that do not fit the columns."""
    width = max((l.count("+") for l in block if l[0] == "+"), default=0)
    head = next((l for l in block if l[0] == "|"), None)
    if head and width >= head.count("|") > 1:
        block = ["|".join(l.split("|")[:width]) + "|" if l[0] == "|" and l.count("|") >= width else l for l in block]
        head = next(l for l in block if l[0] == "|")
    if head and head.endswith("|"):
        border = re.sub(r"[^+]", "-", head.replace("+", "-").replace("|", "+"))
        block = [border if l[0] == "+" and l.count("+") != border.count("+") else l for l in block]
    return block


def clean_statement(lines):
    out = []
    for l in lines:
        s = l.replace("\u00a0", " ").replace("\U0001f512", "").rstrip()
        s = s.replace("\\|", "|")
        if re.fullmatch(r"(?i)\s*level:?\s*(easy|medium|hard)?\s*|\s*online movie streaming services\s*", s) or \
                s.strip() in ("中文文档", "SQL Schema", "Easy", "Medium", "Hard", "Title Description", "```", "```text"):
            continue
        s = re.sub(r"\.?=\s*create table and insert values$", ".", s)
        out.append(s)
    md, block = [], []
    for s in out + [""]:
        if s.lstrip().startswith("--------+"):           # border without its first "+"
            s = "+" + s.strip()
        if IS_TAB.match(s):
            block.append(s.strip())
            continue
        if block:
            md += ["```", *tidy_table(block), "```"]
            block = []
        md.append(s)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(md)).strip()


def ascii_tables(md):
    """[(caption, header, rows)]"""
    res, last = [], ""
    for i, part in enumerate(re.split(r"^```$", md, flags=re.M)):
        if i % 2 == 0:
            ls = [l.strip() for l in part.splitlines() if l.strip()]
            last = " / ".join(ls[-2:]) if ls else last
            cap = ls[-1] if ls else ""
            before = last
        else:
            rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in part.splitlines()
                    if l.strip().startswith("|") and not re.fullmatch(r"[|\s:+-]*-[|\s:+-]*", l.strip())]
            for k in range(len(rows) - 1, 1, -1):       # a wrapped cell: first column empty
                if rows[k][0] == "" and len(rows[k]) == len(rows[k - 1]) > 1:
                    rows[k - 1] = [(a + " " + b).strip() for a, b in zip(rows[k - 1], rows.pop(k))]
            if rows:
                res.append((cap, before, rows[0], rows[1:]))
    return res


def example_parts(md):
    schema, inputs, output = {}, {}, None
    for cap, before, head, rows in ascii_tables(md):
        low = [h.lower() for h in head]
        if low[0] in ("column name", "column_name") or (len(low) == 2 and low[1] in ("type", "data type")):
            m = re.search(r"(?i)table\s*:\s*`?(\w+)", before) or re.search(r"(?i)\btable\s+`?(\w+)", cap) or re.search(r"(\w+)", cap)
            if m:
                schema[m[1]] = [(r[0], r[1] if len(r) > 1 else "") for r in rows]
            continue
        is_out = re.match(r"(?i)\W*(the\s+)?(expected\s+)?(output|results?)\b[^.]{0,30}\W*$", cap)
        if is_out and output is None:
            output = (head, rows)
        elif not is_out and output is None:
            m = re.search(r"(?i)`?(\w+)`?\s*(?:table)?\s*:?\s*$", re.sub(r"(?i)\s*table\s*:?\s*$", "", cap)) or \
                re.search(r"(?i)table\s*:?\s*`?(\w+)", cap)
            if m:
                inputs[m[1]] = (head, rows)
    return schema, inputs, output


def norm(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return round(float(v), 4)
    s = str(v).strip()
    if s.lower() in ("null", "none", "nan", "nat"):
        return None
    if re.fullmatch(r"-?\d+(\.\d+)?|-?\.\d+", s):
        return round(float(s), 4)
    m = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[ T](\d{1,2}:\d{2}(?::\d{2})?)(?:\.0+)?)?", s)
    if m:
        t = m[4] or ""
        if t.count(":") == 1:
            t += ":00"
        t = "" if t in ("", "00:00:00", "0:00:00") else " " + t.zfill(8)
        return f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}{t}"
    return s


def norm_rows(rows, ordered):
    r = [[norm(v) for v in x] for x in rows]
    return r if ordered else sorted(r, key=repr)


def matches(example, cols, rows, ordered):
    head, ex = example
    if [h.lower() for h in head] != [c.lower() for c in cols]:
        return f"columns {cols} instead of {head}"
    if norm_rows(ex, ordered) != norm_rows(rows, ordered):
        if ordered and norm_rows(ex, False) == norm_rows(rows, False):
            return "right rows, wrong order"
        return "different rows"
    return None


def needs_order(md):
    t = re.sub(r"\s+", " ", re.sub(r"```.*?```", " ", md, flags=re.S))
    if re.search(r"(?i)\b(in|with) any order\b|any order\.|order does(n't| not) matter", t):
        return False
    return bool(re.search(r"(?i)(result|table|output|answer|rows|it|them|solution)\b[^.]{0,60}\b(order(ed)?( the .{0,20})?|sort(ed)?) by|"
                          r"\b(order|sort) (the )?(result|output|table|rows|by)|(result|table|output)[^.]{0,60}(ascending|descending) order|"
                          r"\border(ed)? by\b[^.]{0,80}(ascending|descending|asc|desc)", t))


# ---------------------------------------------------------------- files
def scan():
    """number -> {'sql': [(path, multi)], 'pandas': [...]}, skipped list"""
    d = collections.defaultdict(lambda: {"sql": [], "pandas": []})
    skipped = []
    files = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard"], cwd=REPO,
                           capture_output=True).stdout.decode("utf-8").splitlines()
    count = collections.Counter()
    for f in sorted(files):
        m = re.search(rf"(?i)/(leetcode|ankit)_(\d+)_({MONTH})_(?:(20\d\d)_)?([^/]*)\.(sql|ipynb)$", f)
        if f.startswith("PRACTICE_APP/") or not m:
            continue
        kind, ext = m[1].lower(), "sql" if m[6].lower() == "sql" else "pandas"
        count[f"{kind}_{ext}"] += 1
        if "/PYSPARK/" in f.upper():
            skipped.append((f, "PySpark notebook, not pandas; no SQL file for this problem"))
            continue
        if not (REPO / f).read_text(encoding="utf-8", errors="replace").strip():
            skipped.append((f, "empty file"))
            continue
        nums = ["A" + m[5][:3]] if kind == "ankit" else re.findall(r"\d+", m[5])
        for n in nums:
            if n in SKIP:
                skipped.append((f, SKIP[n]))
            else:
                d[n][ext].append((f, len(nums) > 1))
    return d, skipped, count


def place(path):
    parts = path.split("/")
    i = next(i for i, p in enumerate(parts) if p.upper() in ("SQL", "PANDAS"))
    return "/".join(parts[:i]), parts[i + 1].capitalize()


HEAD = re.compile(r"^\s*(?:#+\s*)*(?:-{2,3}\s*)?\.?(\d{3,4})\s*\.?\s+(\S.*)$")


def sections(lines, num, multi):
    """Lines of problem num inside a file with several problems."""
    if not multi:
        return lines
    marks = [(i, HEAD.match(l)[1]) for i, l in enumerate(lines) if re.match(r"^\s*(#+\s*)*(--\s*)\d{3,4}\. [A-Z]", l)]
    for k, (i, n) in enumerate(marks):
        if n == num:
            return lines[i:marks[k + 1][0] if k + 1 < len(marks) else len(lines)]
    if marks and num not in [n for _, n in marks]:
        return lines[:marks[0][0]]
    return []


LABEL = re.compile(r"(?i)^\s*-{2,3}\s*(?:my\s+)?(?:method\s+)?(?:m|method)\s*-?\s*(\d+)\b\s*(.*)$")
OTHER = re.compile(r"(?i)^\s*-{2,3}\s*(my method not working|not working|wrong answer|most elegant solution|1 join is not sufficient.*)\s*$")
DDL_LINE = re.compile(r"(?i)^\s*(create\s+table|insert\s|drop\s+(table|procedure)|truncate|alter\s+table|use\s|delete\s+from|update\s)")
QUERY_LINE = re.compile(r"(?i)^\s*\(?\s*(with|select)\b")


def parse_sql(path, num, multi):
    lines = (REPO / path).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    lines = sections(lines, num, multi)
    for old, new in OVERRIDES.get(num, {}).get("statement_sub", []):
        lines = re.sub(old, new, "\n".join(lines), flags=re.M).splitlines()
    if lines and HEAD.match(lines[0]) and not lines[0].lstrip().startswith("--"):
        lines[0] = "-- " + lines[0].strip()
    is_comment = lambda l: l.lstrip().startswith(("--", "#")) or not l.strip()
    a = next((i for i, l in enumerate(lines) if not is_comment(l)), len(lines))
    head = a
    while head and LABEL.match(next((l for l in reversed(lines[:head]) if l.strip()), "")):
        head = max(i for i in range(head) if lines[i].strip())      # "-- m1" directly after the statement
    st = lines[:head]
    title = None
    if st and HEAD.match(st[0]) and not num.startswith("A"):
        title = HEAD.match(st[0])[2]
        st = st[1:]
    # setup region: until the first line that starts a query
    q = next((i for i in range(a, len(lines)) if QUERY_LINE.match(lines[i])), len(lines))
    b = q
    while b > head and is_comment(lines[b - 1]):
        b -= 1
    b = max(b, head)
    text = "\n".join(lines[a:b])
    text = re.sub(r"(?im)^(create\s+table|insert\s+into|drop\s+table|truncate\s)", r";\1", text)     # missing ";"
    text = re.sub(r"('\d{4})[ \t]*\n[ \t]*(-\d\d-\d\d)", r"\1\2", text)                       # date broken over two lines
    setup = statements(text) if b > a else []
    rest = lines[b:]
    note = None
    # a later CREATE TABLE belongs to a follow-up question
    cut = next((i for i, l in enumerate(rest) if re.match(r"(?i)\s*create\s+table", l)), None)
    if cut is not None:
        while cut and is_comment(rest[cut - 1]):
            cut -= 1
        rest, note = rest[:cut], "follow-up question at the end of the SQL file was not imported"
    return {"title": title, "statement": [unmark(l) for l in st], "setup": setup,
            "solutions": split_solutions(rest), "note": note}


def split_solutions(rest):
    chunks, cur = [], {"label": None, "note": "", "lines": []}

    def has_code(ls):
        return any(l.strip() and not l.lstrip().startswith(("--", "#")) for l in ls)
    for l in rest:
        m, o = LABEL.match(l), OTHER.match(l)
        if (m or o) and has_code(cur["lines"]):
            back = []                                   # "-- improve:" lines right above a label belong to it
            while cur["lines"] and re.match(r"\s*--", cur["lines"][-1]):
                back.insert(0, cur["lines"].pop())
            chunks.append(cur)
            cur = {"label": None, "note": "", "lines": back}
        if (m or o) and not cur["label"]:
            cur["label"] = "m" + m[1] if m else "other"
            cur["note"] = (m[2] if m else o[1]).strip(" :=-")
            if cur["note"]:
                cur["lines"].append(l)
            continue
        cur["lines"].append(l)
    chunks.append(cur)
    out = []
    for c in chunks:
        code = space_comments("\n".join(c["lines"]).strip("\n").rstrip())
        if not strip_comments(code).strip("; \n"):       # empty or fully commented out
            continue
        first = next(i for i, l in enumerate(c["lines"]) if l.strip() and not l.lstrip().startswith("--"))
        intro = c["note"] + " " + " ".join(l for l in c["lines"][:first] if "improve:" not in l)
        out.append({"label": c["label"], "code": code, "bad": bool(BAD.search(intro))})
    used = {c["label"] for c in out}
    for c in out:
        if c["label"] in (None, "other"):
            c["label"] = "m1" if "m1" not in used else "alt"
            used.add(c["label"])
        if c["bad"]:
            c["label"] += " (marked wrong in the file)"
    return out


# ---------------------------------------------------------------- notebooks
RUNNER = r'''
import sys, json, io, contextlib, ast
import pandas as pd, numpy as np
cells = json.loads(sys.stdin.read())
g = {"__name__": "nb"}
err = None
first = {}


def dump(v):
    return {"cols": [str(c) for c in v.columns], "types": [str(t) for t in v.dtypes],
            "rows": [[None if pd.isna(x) else str(x) for x in r] for r in v.astype(object).values.tolist()]}


def frames():
    return {k: v for k, v in g.items() if not k.startswith("_") and isinstance(v, pd.DataFrame)}


with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    try:
        for c in cells:
            for node in ast.parse(c).body:
                exec(compile(ast.Module([node], []), "cell", "exec"), g)
                for k, v in frames().items():
                    if k not in first:
                        first[k] = dump(v)
    except BaseException as e:
        err = f"{type(e).__name__}: {e}"
out = {k: dump(v) for k, v in frames().items()}
sys.stdout.write(json.dumps({"dfs": out, "first": first, "err": err}))
'''


def run_cells(cells):
    with tempfile.TemporaryDirectory() as d:
        try:
            p = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", RUNNER], input=json.dumps(cells).encode(),
                               capture_output=True, timeout=300, cwd=d)
            return json.loads(p.stdout.decode("utf-8"))
        except Exception as e:
            return {"dfs": {}, "first": {}, "err": repr(e)}


def tree_of(code):
    try:
        return ast.parse(code)
    except SyntaxError:
        return None


def has_python(code):
    t = tree_of(code)
    return t is None or bool(t.body)


BUILTIN = set(dir(builtins)) | {"pd", "np", "display", "__name__"}


def facts(node):
    """What one top-level statement does with names."""
    read, bound, inner, mutates = set(), set(), set(), None
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            (read if isinstance(n.ctx, ast.Load) else bound).add(n.id)
        elif isinstance(n, ast.arg):
            inner.add(n.arg)
        elif isinstance(n, ast.comprehension):
            inner |= {x.id for x in ast.walk(n.target) if isinstance(x, ast.Name)}
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            bound.add(n.name)
        elif isinstance(n, ast.alias):
            bound.add((n.asname or n.name).split(".")[0])
    if isinstance(node, ast.FunctionDef):
        inner |= bound - {node.name}
        bound = {node.name}
    target = node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None)
    column = None
    if isinstance(target, (ast.Subscript, ast.Attribute)) and isinstance(target.value, ast.Name):
        mutates = target.value.id
        key = getattr(target, "slice", None)
        column = key.value if isinstance(key, ast.Constant) else getattr(target, "attr", None)
    return {"read": read - inner - BUILTIN, "bound": bound - inner, "mutates": mutates, "column": column}


def code_parts(code, cell):
    t = tree_of(code)
    return [{**facts(n), "node": n, "src": ast.get_source_segment(code, n), "cell": cell} for n in t.body] if t else []


def is_literal(node):
    try:
        ast.literal_eval(node)
        return True
    except ValueError:
        return False


def literal_columns(call, data):
    """Column names of pd.DataFrame(<sample data>), or None. data: name -> literal value."""
    if not isinstance(call, ast.Call) or getattr(call.func, "attr", "") != "DataFrame" or not call.args:
        return None
    arg = call.args[0]
    value = data.get(arg.id) if isinstance(arg, ast.Name) else ast.literal_eval(arg) if is_literal(arg) else None
    names = next((k.value for k in call.keywords if k.arg == "columns"), None)
    if value is None:
        return None
    if names is not None:
        return ast.literal_eval(names) if is_literal(names) else None
    if isinstance(value, dict):
        return list(value)
    return list(value[0]) if isinstance(value, list) and value and isinstance(value[0], dict) else None


def use_app_tables(code, tables, earlier):
    """A method that builds its own copy of the sample data gets the app's table instead."""
    by_cols = {tuple(sorted(c["name"].lower() for c in t["columns"])): t["py_name"] for t in tables}
    ps = code_parts(code, 0)
    data = {n: ast.literal_eval(p["node"].value) for p in earlier + ps
            if isinstance(p["node"], ast.Assign) and is_literal(p["node"].value) for n in p["bound"]}
    new = {}                                            # statement index -> replacement
    for i, p in enumerate(ps):
        cols = literal_columns(p["node"].value, data) if isinstance(p["node"], ast.Assign) and len(p["bound"]) == 1 else None
        table = cols and by_cols.get(tuple(sorted(str(c).lower() for c in cols)))
        if table:
            name = min(p["bound"])
            new[i] = [] if name == table else [f"{name} = {table}.copy()"]
    if not new:
        return code
    left = [p for i, p in enumerate(ps) if i not in new]
    new.update({i: [] for i, p in enumerate(ps) if i not in new and p["bound"] & set(data) and
                isinstance(p["node"], ast.Assign) and is_literal(p["node"].value) and not any(p["bound"] & q["read"] for q in left)})
    lines = code.splitlines()
    for i in sorted(new, reverse=True):
        n = ps[i]["node"]
        lines[n.lineno - 1:n.end_lineno] = new[i]
    return "\n".join(lines).strip("\n")


def only_setup(code, tables):
    """True for a cell that only converts input columns and computes nothing."""
    cols = {(t["py_name"], c["name"]) for t in tables for c in t["columns"]}
    return all(isinstance(p["node"], (ast.Import, ast.ImportFrom)) or (p["mutates"], p["column"]) in cols
               for p in code_parts(code, 0))


def prelude(code, earlier, tables, env):
    """The app runs each method alone, with only the input tables defined. Return the statements of
    other cells (setup: cell 0, then the earlier methods) that the method needs to run like that."""
    cols = {t["py_name"]: [c["name"] for c in t["columns"]] for t in tables}
    by_cols = {tuple(sorted(c.lower() for c in v)): k for k, v in cols.items()}
    own, need, have = code_parts(code, -1), set(), set()
    for p in own:
        need |= p["read"] - have
        have |= p["bound"]
    words = lambda node: {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)} | \
        {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
    text = set().union(*(words(p["node"]) for p in own))
    made = {(p["mutates"], p["column"]) for p in own}
    named = {n.arg for p in own for n in ast.walk(p["node"]) if isinstance(n, ast.keyword)}
    lines = []
    for i, p in reversed(list(enumerate(earlier))):
        if isinstance(p["node"], ast.Expr):
            continue
        m = p["mutates"]
        if m in cols and any(q["cell"] == p["cell"] > 0 and m in q["bound"] for q in earlier[:i]):
            continue                                    # no longer the input table there
        if m in cols:                                   # a column added to an input table
            if m in need and p["column"] in text and p["column"] not in {*cols[m], *named} and (m, p["column"]) not in made:
                lines.insert(0, p["src"])
                made.add((m, p["column"]))
                text |= words(p["node"])
                need |= p["read"]
        elif m in need:
            lines.insert(0, p["src"])
            need |= p["read"]
        hit = (p["bound"] & need) - set(cols)
        if not hit or (p["cell"] and hit & p["read"]):  # methods start from the data, not from another method's result
            continue
        name = min(hit)
        f = env["first"].get(name) if p["cell"] == 0 else None
        same = f and by_cols.get(tuple(sorted(c.lower() for c in f["cols"])))
        lines.insert(0, f"{name} = {same}.copy()" if same else p["src"])
        need -= hit
        need |= set() if same else p["read"]
    for t in tables:                                    # notebook columns spelled in another case
        f = env["first"].get(t["py_name"])
        ren = {c: x for c in cols[t["py_name"]] for x in (f["cols"] if f else []) if x != c and x.lower() == c.lower() and x in text}
        if ren and t["py_name"] in need:
            lines.insert(0, f"{t['py_name']} = {t['py_name']}.rename(columns={ren})")
    return "\n".join(dict.fromkeys(lines))


PLABEL = re.compile(r"(?i)^\s*#+\s*(?:m|method)\s*-?\s*(\d+)\b\s*(.*)$")


def parse_nb(path, num, multi):
    nb = json.loads((REPO / path).read_text(encoding="utf-8"))
    src = lambda c: "".join(c["source"])
    title, statement = None, []
    md = next((src(c) for c in nb["cells"] if c["cell_type"] == "markdown"), "")
    ls = md.splitlines()
    if ls and HEAD.match(ls[0]):
        head_num = HEAD.match(ls[0])[1]
        title = HEAD.match(ls[0])[2]
    else:
        head_num = num
    if head_num == num or num.startswith("A"):
        body = [unmark(l) for l in ls[1:]]
        statement = [l for l in body if not (HEAD.match(l) and HEAD.match(l)[1] == num)]
    else:
        title = None
    codes = [src(c) for c in nb["cells"] if c["cell_type"] == "code" and src(c).strip()]
    first_problem = head_num == num
    if multi:
        new = []
        for c in codes:
            parts = sections(c.splitlines(), num, True) if re.search(r"(?m)^#\s*--\s*\d{3,4}\. [A-Z]", c) else \
                (c.splitlines() if first_problem else [])
            if not first_problem:
                parts = [l for l in parts if not re.match(r"#\s*--", l)]
            new.append("\n".join(parts).strip("\n"))
        codes = [c for c in new if c.strip()]
    lab = lambda c: next((PLABEL.match(l) for l in c.splitlines()[:3] if PLABEL.match(l)), None)
    # setup = everything before the first labelled cell, or the first cell if that one is labelled/has the data
    k = next((i for i, c in enumerate(codes) if lab(c)), None)
    if k is None:
        k = 1 if codes else 0
    setup = codes[:k] if k else codes[:1]
    sols = codes[k:] if k or not codes else codes
    if len(codes) == 1:
        sols = codes
    out, num_seen = [], 0
    for c in sols:
        m = lab(c)
        live = [l for l in c.splitlines() if l.strip()]
        if not live or (not m and all(re.match(r"\s*(#|print\()", l) for l in live) and out):
            continue
        num_seen = int(m[1]) if m else num_seen + 1
        name, note = f"m{num_seen}", (m[2].strip(" :=-") if m else "")
        intro = note + " " + (live[1] if len(live) > 1 and live[1].startswith("#") and "improve" not in live[1] else "")
        body = c.splitlines()
        if m and not note:
            body = [l for l in body if not PLABEL.match(l)] if PLABEL.match(body[0]) else body
        body = "\n".join(body).strip("\n").rstrip()
        bad = bool(BAD.search(intro))
        if bad:
            name += " (marked wrong in the file)"
        if out and out[-1]["label"] == name:            # same label again: continuation of the method
            out[-1]["code"] += "\n\n" + body
            continue
        out.append({"label": name, "code": body, "bad": bad})
    env = run_cells(setup)
    text = "\n".join(c["code"] for c in out)
    out = [c for c in out if has_python(c["code"])]     # drops fully commented-out cells
    env["setup"] = [p for c in setup for p in code_parts(c, 0)]
    env["uses"] = {n: len(re.findall(rf"\b{re.escape(n)}\b", text)) for n in env["dfs"]}
    return {"title": title, "statement": statement, "solutions": out, "env": env}


def snake(n):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", n).lower()


def match_frames(tables, data, env):
    """py_name per table, by equal column sets; content, then use in the methods, break ties."""
    res, used = {}, set()
    for t in tables:
        cols = [c["name"].lower() for c in t["columns"]]
        best = None
        for i, (n, f) in enumerate([*env["dfs"].items(), *env["first"].items()]):
            if n in used or sorted(x.lower() for x in f["cols"]) != sorted(cols):
                continue
            idx = [[x.lower() for x in f["cols"]].index(c) for c in cols]
            same = norm_rows([[r[j] for j in idx] for r in f["rows"]], False) == norm_rows(data[t["sql_name"]], False)
            named = snake(t["sql_name"]).rstrip("s") in n.lower()
            key = (env["uses"].get(n, 0) > 0, same, named, env["uses"].get(n, 0), -i)
            if best is None or key > best[0]:
                best = (key, n, same)
        if best:
            used.add(best[1])
            res[t["sql_name"]] = (best[1], best[2])
    return res


# ---------------------------------------------------------------- tables
def sql_type(name, stmt_type, values):
    t = stmt_type.lower()
    if "datetime" in t or "timestamp" in t:
        return "DATETIME"
    if t.startswith("date"):
        return "DATE"
    if t.startswith("time"):
        return "TIME"
    if t in ("int", "integer", "bigint", "tinyint", "smallint"):
        return "INT"
    if t.startswith("bool"):
        return "TINYINT(1)"
    if t.startswith(("decimal", "float", "double", "numeric")):
        return "DECIMAL(10,2)" if t.startswith("dec") else "DOUBLE"
    return "VARCHAR(255)"


def lit(v):
    return "NULL" if v is None else str(v) if isinstance(v, (int, float)) else \
        "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def tables_from_example(schema, inputs):
    """DDL and INSERTs built from the statement when the file has none."""
    out = []
    for n, (head, rows) in inputs.items():
        sch = next((v for k, v in schema.items() if k.lower() == n.lower()), [])
        types = {c.lower(): t for c, t in sch}
        out.append(f"CREATE TABLE `{n}` (" + ", ".join(f"`{h}` {sql_type(h, types.get(h.lower(), ''), None)}" for h in head) + ")")
        if rows:
            out.append(f"INSERT INTO `{n}` (" + ", ".join(f"`{h}`" for h in head) + ") VALUES " + ",".join(
                "(" + ",".join(lit(None if c.lower() == "null" else c) for c in r) + ")" for r in rows))
    return out


def load_tables(setup, schema, inputs, warn):
    names, inserted, run = [], set(), []
    for s in setup:
        safe = setup_statement(s)
        t = target(safe) if safe else None
        verb = safe.split()[0].lower() if safe else ""
        if safe is None:
            if not re.match(r"(?i)(use|delete|drop\s+procedure)\b", strip_comments(s)):
                warn.append("setup statement not run: " + strip_comments(s)[:60].replace("\n", " "))
            continue
        if verb == "truncate" and t.lower() in inserted:
            warn.append("SQL file reloads the tables with a second example; only the first one was imported")
            break
        if verb == "insert":
            inserted.add(t.lower())
        if verb == "create" and t.lower() not in [n.lower() for n in names]:
            names.append(t)
        run.append(safe)
    mysql("SET FOREIGN_KEY_CHECKS=0;\n" + ";\n".join(run) + ";", xml=False)
    tables, data = [], {}
    for n in names:
        cols = describe(n)
        if not cols:
            continue
        sn = next((k for k in list(schema) + list(inputs) if k.lower() == n.lower()), n)
        spell = {}
        for src in ([c for c, _ in next((v for k, v in schema.items() if k.lower() == n.lower()), [])],
                    next((v[0] for k, v in inputs.items() if k.lower() == n.lower()), [])):
            spell.update({c.lower(): c for c in src})
        rs = rowsets(mysql(f"SELECT * FROM `{n}`;"))
        rows = [[typed(v, c["data_type"]) for (_, v), c in zip(r, cols)] for r in (rs[0] if rs else [])]
        ex = next((v for k, v in inputs.items() if k.lower() == n.lower()), None)
        if ex:
            head, erows = ex
            low, clow = [h.lower() for h in head], [c["name"].lower() for c in cols]
            if sorted(low) != sorted(clow):
                warn.append(f"MISMATCH {sn}: columns in the file {[c['name'] for c in cols]}, in the statement {head}")
            else:
                idx = [low.index(c) for c in clow]
                want = [[norm(r[j]) if j < len(r) else None for j in idx] for r in erows]
                have = [[norm(v) for v in r] for r in rows]
                if sorted(want, key=repr) != sorted(have, key=repr):
                    miss = [w for w in want if w not in have]
                    extra = [h for h in have if h not in want]
                    warn.append(f"MISMATCH {sn}: {len(rows)} rows in the file, {len(erows)} in the statement; "
                                f"only in statement {miss[:2]}, only in file {extra[:2]}")
                else:                                   # use the statement's row order
                    pool = list(zip(have, rows))
                    rows = [pool.pop(next(i for i, p in enumerate(pool) if p[0] == w))[1] for w in want]
        key = primary_key(n)
        tables.append({"sql_name": sn, "py_name": snake(sn), **({"primary_key": [spell.get(k.lower(), k) for k in key]} if key else {}),
                       "columns": [{"name": spell.get(c["name"].lower(), c["name"]), "type": c["type"]} for c in cols]})
        data[sn] = rows
    return tables, data


def reload(tables, data):
    """Recreate the scratch tables exactly as the app will (primary key, no other keys)."""
    reset_scratch()
    sql = []
    for t in tables:
        sql.append(f"CREATE TABLE `{t['sql_name']}` (" + ", ".join(f"`{c['name']}` {c['type']}" for c in t["columns"]) +
                   (", PRIMARY KEY (" + ", ".join(f"`{k}`" for k in t["primary_key"]) + ")" if t.get("primary_key") else "") + ")")
        if data[t["sql_name"]]:
            sql.append(f"INSERT INTO `{t['sql_name']}` VALUES " +
                       ",".join("(" + ",".join(lit(v) for v in r) + ")" for r in data[t["sql_name"]]))
    mysql(";\n".join(sql) + ";", xml=False)


# ---------------------------------------------------------------- one problem
def fix_md(md, ov):
    """md_sub: [pattern, replacement, count?] applied to the finished statement."""
    for old, new, *n in ov.get("md_sub", []):
        md, done = re.subn(old, new, md, count=n[0] if n else 0)
        if not done:
            raise ValueError(f"md_sub no longer matches: {old[:60]}")
    return md


def build(num, files, log):
    ov = OVERRIDES.get(num, {})
    warn, review = [], []
    sqls = [(p, parse_sql(p, num, m)) for p, m in sorted(files["sql"], key=lambda x: x[1])]
    nbs = [(p, parse_nb(p, num, m)) for p, m in sorted(files["pandas"], key=lambda x: x[1])]
    pid = "ankit-" + num[1:] if num.startswith("A") else "lc-" + num
    topic, diff = place((sqls or nbs)[0][0])

    # statement: the SQL file's, or the notebook's when only that one has an output table
    cands = [clean_statement(x["statement"]) for _, x in sqls + nbs]
    cands = [c for c in cands if c]
    md = next((c for c in cands if example_parts(c)[2]), cands[0] if cands else "")
    schema, inputs, output = example_parts(md)
    title = ov.get("title") or next((x["title"] for _, x in sqls + nbs if x["title"]), None)
    if not title and num.startswith("A"):
        title = re.sub(r"(?i).*/ankit_\d+_[a-z]+_\d{4}_\d+_|\.\w+$", "", (sqls or nbs)[0][0]).replace("_", " ")
        title = title[0].upper() + title[1:]
    title = title.replace("\U0001f512", "").strip()
    ordered = ov.get("ordered", needs_order(md))
    if output is None:
        review.append("no sample result table parsed")

    reset_scratch()
    setup = next((x["setup"] for _, x in sqls if x["setup"]), [])
    if not setup or ov.get("from_statement"):
        review.append(ov.get("from_statement") or "no CREATE/INSERT in the SQL file; tables built from the statement example")
        built = tables_from_example(schema, inputs)
        creates = [s for s in setup if re.match(r"(?i)create", strip_comments(s))]
        if {target(strip_comments(s)).lower() for s in creates} == {n.lower() for n in inputs}:     # keep the file's types and keys
            built = creates + [s for s in built if s.startswith("INSERT")]
        setup = built
    setup = setup + ov.get("setup_extra", [])
    tables, data = load_tables(setup, schema, inputs, warn)
    for t in tables:                                    # a key the statement rules out would forbid valid test data
        about = re.search(rf"(?is)table\s*:\s*`?{t['sql_name']}\b(.*?)(?=\btable\s*:|\bwrite\b|\Z)", md)
        if "primary_key" in t and about and re.search(
                r"(?i)no primary key|(may|might) (have|contain) (duplicate|repeated)", about[1]):
            review.append(f"{t['sql_name']}: the SQL file declares a primary key, but the statement allows duplicate rows; key left out")
            del t["primary_key"]
    if ov.get("tables"):
        tables = [t for t in tables if t["sql_name"].lower() in [x.lower() for x in ov["tables"]]]
        data = {t["sql_name"]: data[t["sql_name"]] for t in tables}
    if not tables:
        raise ValueError("no tables")
    reload(tables, data)

    sols = {"sql": [], "pandas": []}
    for lang, group in (("sql", sqls), ("pandas", nbs)):
        for k, (p, x) in enumerate(group):
            for s in x["solutions"]:
                key = re.sub(r"\s+", "", strip_comments(s["code"]) if lang == "sql" else s["code"]).rstrip(";").lower()
                if any(o["key"] == key for o in sols[lang]):
                    continue
                label = s["label"] + (f" [{Path(p).stem}]" if k else "")
                n = sum(re.sub(r" \(\d+\)$", "", o["label"]) == label for o in sols[lang])
                label += f" ({n + 1})" if n else ""
                sols[lang].append({**s, "label": label, "key": key, "src": s})
    for _, x in sqls:
        if x["note"]:
            review.append(x["note"])

    # reference
    tried, ref = [], None
    for s in sorted(sols["sql"], key=lambda s: (s["bad"], s["label"] != ov.get("use"))):
        why = "no runnable SELECT"
        for q in statements(s["code"]):
            try:
                cols, kinds, rows = run_query(q)
            except (SqlError, subprocess.TimeoutExpired) as e:
                why = str(e).splitlines()[0][:150]
                continue
            why = matches(output, cols, rows, ordered) if output else None
            if why is None:
                if ref is None and not s["bad"]:
                    ref = (strip_comments(q), cols, rows, s["label"])
                break
        tried.append((s["label"], s["bad"], why))
    log["methods"][pid] = [(a, b, c) for a, b, c in tried if c]
    if ov.get("reference_sql"):
        cols, kinds, rows = run_query(ov["reference_sql"])
        why = matches(output, cols, rows, ordered) if output else None
        if why and not ov.get("accept_mismatch"):
            raise ValueError(f"override reference does not match the statement example: {why}: {cols} {rows}")
        ref = (ov["reference_sql"], cols, rows, "importer")
        review.append("reference written by importer" + (": " + ov["why"] if ov.get("why") else ""))
        if why:
            review.append("reference output differs from the statement example: " + ov["accept_mismatch"])
    if ref is None:
        raise ValueError(f"no reference: {tried}")
    if output is None and ref[3] != "importer":
        review.append(f"reference is the first SQL solution that runs ({ref[3]}); not checked against an example")
    if re.search(r"(?i)\b(curdate|now|current_date|current_timestamp|sysdate|rand|uuid)\b\s*\(?", blank_strings(ref[0])):
        review.append("reference depends on the current date or on random values")

    for t in tables:
        k = next((k for k in schema if k.lower() == t["sql_name"].lower()), None)
        if schema and k is None:
            warn.append(f"MISMATCH {t['sql_name']}: the statement describes {sorted(schema)}")
        elif schema and sorted(c.lower() for c, _ in schema[k]) != sorted(c["name"].lower() for c in t["columns"]):
            warn.append(f"MISMATCH {k}: columns {[c['name'] for c in t['columns']]}, described as {[c for c, _ in schema[k]]}")
    # py names
    for p, x in nbs:
        env = x["env"]
        if env["err"]:
            warn.append(f"notebook setup cell failed: {env['err'][:120]}")
        found = match_frames(tables, data, env)
        for t in tables:
            if t["sql_name"] in found:
                t["py_name"] = found[t["sql_name"]][0]
                if not found[t["sql_name"]][1]:
                    warn.append(f"MISMATCH {t['sql_name']}: notebook DataFrame {t['py_name']} has other sample rows than the SQL file")
            else:
                warn.append(f"no notebook DataFrame with the columns of {t['sql_name']}; py_name is {t['py_name']}")
        break
    for _, x in nbs:                                    # make every method runnable on its own
        earlier = list(x["env"]["setup"])
        for k, sol in enumerate(x["solutions"], 1):
            for s in [s for s in sols["pandas"] if s["src"] is sol]:
                s["code"] = use_app_tables(s["code"], tables, earlier)
                pre = prelude(s["code"], earlier, tables, x["env"])
                if only_setup(s["code"], tables):
                    sols["pandas"].remove(s)
                elif pre:
                    s["code"] = "# taken from other cells of the notebook\n" + pre + "\n\n" + s["code"]
            earlier += code_parts(sol["code"], k)
    names = [t["py_name"] for t in tables]
    if len(set(names)) != len(names):
        raise ValueError(f"duplicate py_name {names}")

    review += [w.replace("MISMATCH ", "sample data differs: ") for w in warn] + ov.get("review", [])
    old = OUT / f"{pid}.json"
    keep = [t for t in json.loads(old.read_text(encoding="utf-8")).get("tests", []) if t.get("kind") != "sample"] if old.exists() else []
    frames = ", ".join(names)
    prob = {
        "id": pid, "number": int(num.lstrip("A")), "title": title, "topic": topic, "difficulty": diff,
        "statement_md": fix_md(md + ov.get("statement_append", ""), ov),
        "source_files": {k: v[0][0] for k, v in (("sql", sqls), ("pandas", nbs)) if v},
        "languages": ["sql", "pandas"], "tables": tables, "ordered": ordered,
        "starter_sql": "-- Write your MySQL query below\n",
        "starter_pandas": f"import pandas as pd\n\n# input DataFrames: {frames}\n# assign the answer DataFrame to `result`\nresult = ...\n",
        "solutions": {k: [{"label": s["label"], "code": s["code"]} for s in v] for k, v in sols.items()},
        "reference_sql": ref[0],
        "tests": [{"name": "sample", "kind": "sample", "data": data, "expected": {"columns": ref[1], "rows": ref[2]}}] + keep,
        "needs_review": review,
    }
    log["ref"][pid] = ref[3]
    log["warn"][pid] = warn
    log["output"][pid] = output is not None
    return prob


# ---------------------------------------------------------------- validation
def validate(p, name):
    e = []
    keys = {"id": str, "number": int, "title": str, "topic": str, "difficulty": str, "statement_md": str, "source_files": dict,
            "languages": list, "tables": list, "ordered": bool, "starter_sql": str, "starter_pandas": str, "solutions": dict,
            "reference_sql": str, "tests": list, "needs_review": list}
    for k, t in keys.items():
        if not isinstance(p.get(k), t):
            e.append(f"{k}: missing or not {t.__name__}")
    if e:
        return e
    e += [f"unknown key {k}" for k in p if k not in keys]
    if p["id"] + ".json" != name or not re.fullmatch(r"lc-\d+|ankit-\d{3}", p["id"]):
        e.append("id does not match the file name or format")
    if p["difficulty"] not in ("Easy", "Medium", "Hard"):
        e.append("difficulty")
    for k in ("title", "statement_md", "reference_sql"):
        if not p[k].strip():
            e.append(f"{k} is empty")
    if p["statement_md"].count("```") % 2:
        e.append("unbalanced ``` fence")
    if set(p["solutions"]) != {"sql", "pandas"} or any(set(s) != {"label", "code"} for v in p["solutions"].values() for s in v):
        e.append("solutions shape")
    for lang, f in p["source_files"].items():
        if lang not in ("sql", "pandas") or not (REPO / f).is_file():
            e.append(f"source file {f}")
    try:
        check_select(p["reference_sql"])
    except SqlError as x:
        e.append(f"reference_sql: {x}")
    cols = {}
    for t in p["tables"]:
        if set(t) - {"primary_key"} != {"sql_name", "py_name", "columns"} or not t["py_name"].isidentifier() or not t["columns"]:
            e.append(f"table {t}")
        if not set(t.get("primary_key", [])) <= {c["name"] for c in t["columns"]}:
            e.append(f"primary key of {t['sql_name']}")
        cols[t["sql_name"]] = t["columns"]
        for c in t["columns"]:
            if set(c) != {"name", "type"} or not re.match(r"[A-Z]+", c["type"]):
                e.append(f"column {c}")
    if len({t["py_name"] for t in p["tables"]}) != len(p["tables"]):
        e.append("duplicate py_name")
    if [t["kind"] for t in p["tests"]].count("sample") < 1:
        e.append("no sample test")
    for t in p["tests"]:
        if not {"name", "kind", "data"} <= set(t) or t["kind"] not in ("sample", "edge"):
            e.append(f"test {t.get('name')}")
            continue
        if set(t["data"]) != set(cols):
            e.append(f"test {t['name']}: data keys")
            continue
        for n, rows in t["data"].items():
            for r in rows:
                if len(r) != len(cols[n]):
                    e.append(f"test {t['name']}: {n} row width {r}")
                for v, c in zip(r, cols[n]):
                    if not (v is None or isinstance(v, (int, float, str))) or isinstance(v, bool):
                        e.append(f"test {t['name']}: value {v!r}")
                    elif isinstance(v, str) and (c["type"] == "DATE" and not re.fullmatch(r"\d{4}-\d\d-\d\d", v) or
                                                 re.match("DATETIME|TIMESTAMP", c["type"]) and
                                                 not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", v)):
                        e.append(f"test {t['name']}: date format {v!r}")
        x = t.get("expected")
        if t["kind"] == "sample" and not x:
            e.append("sample without expected")
        if x and any(len(r) != len(x["columns"]) for r in x["rows"]):
            e.append(f"test {t['name']}: expected width")
    return e


def validate_all():
    bad = {}
    files = sorted(OUT.glob("*.json"))
    for f in files:
        try:
            e = validate(json.loads(f.read_text(encoding="utf-8")), f.name)
        except Exception as x:
            e = [repr(x)]
        if e:
            bad[f.name] = e
    return len(files), bad


# ---------------------------------------------------------------- report
def report(probs, skipped, failed, count, log, n_valid, bad):
    cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    ids = lambda f: [p for p in probs if f(p)]
    written = [i for i, r in log["ref"].items() if r == "importer"]
    mism = [(i, w[9:]) for i, ws in log["warn"].items() for w in ws if w.startswith("MISMATCH ")]
    L = ["# Import report", "", "Generated by `tools/import_problems.py`.", "", "## Counts", "",
         f"- Source files found: {count['leetcode_sql']} Leetcode .sql, {count['leetcode_pandas']} Leetcode .ipynb, "
         f"{count['ankit_sql']} Ankit .sql, {count['ankit_pandas']} Ankit .ipynb (topic folders)",
         f"- Problems written: {len(probs)}",
         f"- With a SQL and a pandas file: {len(ids(lambda p: len(p['source_files']) == 2))}; SQL only: "
         f"{len(ids(lambda p: list(p['source_files']) == ['sql']))}; pandas only: {len(ids(lambda p: list(p['source_files']) == ['pandas']))}",
         f"- Reference taken from the user's SQL: {len(probs) - len(written)}; written by the importer: {len(written)}",
         f"- Reference output checked against the statement's example table: {sum(log['output'].values())}; no example table to check against: "
         f"{len(probs) - sum(log['output'].values())}",
         f"- ordered = true: {len(ids(lambda p: p['ordered']))}",
         f"- Problems with needs_review: {len(ids(lambda p: p['needs_review']))}",
         f"- Validation: {n_valid - len(bad)} of {n_valid} JSON files pass" + (f"; failing: {bad}" if bad else ""),
         "", "## Skipped files", "", "| File | Reason |", "|---|---|"]
    L += [f"| {cell(f)} | {cell(r)} |" for f, r in skipped]
    L += ["", "## Problems that failed to import", ""] + ([f"- {k}: {v}" for k, v in failed.items()] or ["None."])
    L += ["", "## Statement example and sample data differ", "", "The JSON holds the data of the SQL file.", ""]
    L += [f"- {i}: {w}" for i, w in mism] or ["None."]
    L += ["", "## needs_review", "", "| Problem | Reasons |", "|---|---|"]
    L += [f"| {p['id']} | {cell('; '.join(p['needs_review']))} |" for p in probs if p["needs_review"]]
    L += ["", "## User SQL methods that do not reproduce the example", "",
          "Compared the way the judge does (column names, values, and row order when ordered). "
          "Methods marked wrong in the file are included.", "", "| Problem | Method | Result |", "|---|---|---|"]
    L += [f"| {i} | {cell(a)} | {cell(c)} |" for i, v in log["methods"].items() for a, b, c in v]
    (APP / "IMPORT_REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    if "--validate" in sys.argv:
        n, bad = validate_all()
        print(f"{n - len(bad)} of {n} valid")
        for k, v in bad.items():
            print(k, v[:5])
        sys.exit(bool(bad))
    if not os.environ.get("MYSQL_PWD"):
        sys.exit("set MYSQL_PWD to the MySQL root password")
    only = sys.argv[1:]
    d, skipped, count = scan()
    OUT.mkdir(exist_ok=True)
    log = {k: {} for k in ("methods", "ref", "warn", "output")}
    probs, failed = [], {}
    try:
        for num in sorted(d, key=lambda n: (n.startswith("A"), int(n.lstrip("A")))):
            if only and num not in only:
                continue
            try:
                p = build(num, d[num], log)
            except Exception as e:
                failed[num] = f"{type(e).__name__}: {e}"
                print("FAILED", num, failed[num])
                continue
            tmp = OUT / f".{p['id']}.tmp"
            tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            tmp.replace(OUT / f"{p['id']}.json")
            probs.append(p)
    finally:
        drop_scratch()
    n, bad = validate_all()
    if not only:
        report(probs, skipped, failed, count, log, n, bad)
    print(f"written {len(probs)}, failed {len(failed)}, valid {n - len(bad)} of {n}")
    for k, v in bad.items():
        print(k, v[:5])


if __name__ == "__main__":
    main()
