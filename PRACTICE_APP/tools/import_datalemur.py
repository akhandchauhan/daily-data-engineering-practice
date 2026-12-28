#!/usr/bin/env python3
"""
Fetch DataLemur SQL questions and create problem JSON files for the practice app.

Usage:
    python PRACTICE_APP/tools/import_datalemur.py          # fetch all
    python PRACTICE_APP/tools/import_datalemur.py --dry-run # show what would be created
    python PRACTICE_APP/tools/import_datalemur.py <slug>... # fetch specific slugs
"""
import json, os, re, sys, time, urllib.request, urllib.error, html as htmlmod

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(SCRIPT_DIR)
PROBLEMS_DIR = os.path.join(APP_DIR, "problems")

# All 54 DataLemur SQL questions as of Dec 2026
ALL_SLUGS = [
    # Easy (21)
    "sql-histogram-tweets", "matching-skills", "sql-page-with-no-likes",
    "tesla-unfinished-parts", "laptop-mobile-viewership", "sql-average-post-hiatus-1",
    "teams-power-users", "duplicate-job-listings", "completed-trades",
    "sql-avg-review-ratings", "sql-well-paid-employees", "final-account-balance",
    "click-through-rate", "second-day-confirmation", "sql-ibm-db2-product-analytics",
    "cards-issued-difference", "alibaba-compressed-mean", "top-profitable-drugs",
    "non-profitable-drugs", "total-drugs-sales", "frequent-callers",
    # Medium (19)
    "sql-third-transaction", "sql-second-highest-salary", "time-spent-snaps",
    "rolling-average-tweets", "sql-highest-grossing", "sql-top-three-salaries",
    "signup-confirmation-rate", "spotify-streaming-history", "supercloud-customer",
    "odd-even-measurements", "sql-swapped-food-delivery", "sql-bloomberg-stock-min-max-1",
    "best-selling-products", "amazon-shopping-spree", "histogram-users-purchases",
    "alibaba-compressed-mode", "card-launch-success", "international-call-percentage",
    "uncategorized-calls-percentage",
    # Hard (14)
    "user-retention", "yoy-growth-rate", "prime-warehouse-storage",
    "median-search-freq", "updated-status", "consecutive-filing-years",
    "marketing-touch-streak", "pizzas-topping-cost", "patient-call-history",
    "long-calls-growth", "repeated-payments", "reactivated-users",
    "senior-managers-reportees", "total-utilization-time",
]

# Map DataLemur types to MySQL types
TYPE_MAP = {
    "integer": "INT",
    "int": "INT",
    "bigint": "BIGINT",
    "float": "FLOAT",
    "decimal": "DECIMAL(10,2)",
    "numeric": "DECIMAL(10,2)",
    "string": "VARCHAR(200)",
    "varchar": "VARCHAR(200)",
    "text": "TEXT",
    "boolean": "BOOLEAN",
    "timestamp": "DATETIME",
    "datetime": "DATETIME",
    "date": "DATE",
}

# PostgreSQL to MySQL conversion patterns
PG_TO_MYSQL = [
    # DATE_PART / EXTRACT
    (r"DATE_PART\s*\(\s*'(\w+)'\s*,\s*([^)]+)\)", r"EXTRACT(\1 FROM \2)"),
    # ::type casts
    (r"::(?:integer|int|bigint)", ""),
    (r"::(?:numeric|decimal)(?:\(\d+,\d+\))?", ""),
    (r"::(?:varchar|text)(?:\(\d+\))?", ""),
    (r"::date", ""),
    (r"::timestamp", ""),
    # INTERVAL syntax: '1 month' -> INTERVAL 1 MONTH
    (r"INTERVAL\s+'(\d+)\s+(day|month|year|hour|minute|second)s?'", r"INTERVAL \1 \2"),
    # GENERATE_SERIES -> recursive CTE (manual, skip for now)
    # ILIKE -> LIKE (MySQL is case-insensitive by default)
    (r"\bILIKE\b", "LIKE"),
    # TRUE/FALSE
    (r"\bTRUE\b", "1"),
    (r"\bFALSE\b", "0"),
    # LIMIT at the end is the same in MySQL
    # STRING_AGG -> GROUP_CONCAT
    (r"STRING_AGG\s*\(([^,]+),\s*([^)]+)\)", r"GROUP_CONCAT(\1 SEPARATOR \2)"),
    # PERCENTILE_CONT is tricky, leave as-is for manual fix
    # NOW() is the same
    # CURRENT_DATE is the same
    # bool comparison
    (r"=\s*true\b", "= 1"),
    (r"=\s*false\b", "= 0"),
]


def fetch_question(slug):
    """Fetch a DataLemur question page and extract structured data."""
    url = f"https://datalemur.com/questions/{slug}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        raw = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        print(f"  HTTP {e.code} for {slug}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"  Error fetching {slug}: {e}", file=sys.stderr)
        return None

    m = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', raw
    )
    if not m:
        print(f"  No __NEXT_DATA__ found for {slug}", file=sys.stderr)
        return None

    try:
        data = json.loads(m.group(1))
        queries = data["props"]["pageProps"]["dehydratedState"]["queries"]
        if not queries:
            return None
        return queries[0]["state"]["data"]
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        print(f"  Parse error for {slug}: {e}", file=sys.stderr)
        return None


def strip_bold(text):
    """Remove markdown bold markers."""
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", text)


def parse_tables(description):
    """Parse table schemas and sample data from the markdown description."""
    tables = []

    # Find all table definitions: ### `tablename` Table:
    table_header_pattern = re.compile(
        r"###\s*`(\w+)`\s*(?:Table|table)\s*:?",
    )

    # Split the description at ### boundaries for easier parsing
    sections = re.split(r"(?=###)", description)

    table_names = []
    for sec in sections:
        m = table_header_pattern.match(sec)
        if m:
            tname = m.group(1)
            if tname not in [t for t, _ in table_names]:
                table_names.append((tname, sec))

    for tname, schema_section in table_names:
        # Parse schema from this section
        columns = []
        lines = schema_section.strip().split("\n")
        in_table = False
        for line in lines:
            line = line.strip()
            if not line.startswith("|"):
                if in_table:
                    break
                continue
            cells = [strip_bold(c.strip()) for c in line.split("|")[1:-1]]
            if not cells:
                continue
            # Skip header row and separator
            if any(c.lower() in ("column name", "column_name", "type") for c in cells):
                in_table = True
                continue
            if all(c.startswith(":") or c.startswith("-") or not c for c in cells):
                continue
            if len(cells) >= 2:
                cname = cells[0].strip()
                ctype = cells[1].strip().lower()
                if cname and ctype:
                    mysql_type = TYPE_MAP.get(ctype, "VARCHAR(200)")
                    columns.append({"name": cname, "type": mysql_type})
                    in_table = True

        # Parse sample data from the Example Input section
        rows = []
        for sec in sections:
            if re.match(rf"###\s*`{re.escape(tname)}`\s*[Ee]xample\s*[Ii]nput", sec):
                data_lines = [l.strip() for l in sec.split("\n") if l.strip().startswith("|")]
                header_done = False
                sep_done = False
                for line in data_lines:
                    cells = [strip_bold(c.strip()) for c in line.split("|")[1:-1]]
                    if not cells:
                        continue
                    # First row with column-like names is the header
                    if not header_done:
                        header_done = True
                        continue
                    # Separator row
                    if all(c.startswith(":") or c.startswith("-") or not c for c in cells):
                        sep_done = True
                        continue
                    # Data row
                    row = []
                    for ci, cell in enumerate(cells):
                        if ci < len(columns):
                            row.append(parse_cell(cell, columns[ci]["type"]))
                        else:
                            row.append(cell)
                    rows.append(row)
                break

        tables.append({
            "sql_name": tname,
            "py_name": tname,
            "columns": columns,
            "sample_rows": rows,
        })

    return tables


def convert_date(value):
    """Convert MM/DD/YYYY HH:MM:SS to YYYY-MM-DD HH:MM:SS for MySQL."""
    # Match MM/DD/YYYY with optional time
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{2}:\d{2}:\d{2}))?", value)
    if m:
        month, day, year = m.group(1), m.group(2), m.group(3)
        time_part = m.group(4) or "00:00:00"
        return f"{year}-{month.zfill(2)}-{day.zfill(2)} {time_part}"
    return value


def parse_cell(value, col_type):
    """Parse a cell value based on column type."""
    value = value.strip()
    if not value or value.lower() == "null" or value.lower() == "none":
        return None
    col_type_upper = col_type.upper()
    if "INT" in col_type_upper or "BIGINT" in col_type_upper:
        try:
            return int(value.replace(",", ""))
        except ValueError:
            return value
    if "FLOAT" in col_type_upper or "DECIMAL" in col_type_upper or "NUMERIC" in col_type_upper:
        try:
            return float(value.replace(",", "").replace("$", ""))
        except ValueError:
            return value
    if "BOOL" in col_type_upper:
        return value.lower() in ("true", "1", "yes")
    if "DATE" in col_type_upper or "TIME" in col_type_upper:
        return convert_date(value)
    return value


def parse_expected(description):
    """Parse the expected output from the description."""
    # Find ### Example Output:
    m = re.search(
        r"###\s*[Ee]xample\s*[Oo]utput[^|]*?(\|.*?)(?=###|\Z)",
        description,
        re.DOTALL,
    )
    if not m:
        return None, None

    block = m.group(1)
    lines = [l.strip() for l in block.strip().split("\n") if l.strip().startswith("|")]
    if len(lines) < 2:
        return None, None

    headers = [strip_bold(c.strip()) for c in lines[0].split("|")[1:-1]]
    rows = []
    for line in lines[1:]:
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if not cells or all(c.startswith(":") or c.startswith("-") for c in cells):
            continue
        row = []
        for cell in cells:
            cell = cell.strip()
            # Try numeric
            try:
                if "." in cell:
                    row.append(float(cell.replace(",", "")))
                else:
                    row.append(int(cell.replace(",", "")))
                continue
            except ValueError:
                pass
            if cell.lower() == "null":
                row.append(None)
            else:
                row.append(cell)
        rows.append(row)

    return headers, rows


def pg_to_mysql(sql):
    """Convert a PostgreSQL query to MySQL."""
    result = sql
    for pattern, replacement in PG_TO_MYSQL:
        result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
    return result


def guess_topic(title, description):
    """Guess the topic category from the title and description."""
    desc_lower = (title + " " + description).lower()
    if any(w in desc_lower for w in ["window", "rolling", "lag", "lead", "rank", "row_number", "dense_rank", "over("]):
        return "WINDOW_FUNCTION"
    if any(w in desc_lower for w in ["join", "inner join", "left join", "cross join"]):
        return "JOIN"
    if any(w in desc_lower for w in ["group by", "having", "count(", "sum(", "avg(", "aggregate"]):
        return "GROUPBY"
    if any(w in desc_lower for w in ["case when", "case statement"]):
        return "CASE WHEN"
    if any(w in desc_lower for w in ["date", "timestamp", "month", "year", "interval"]):
        return "DATE_TIME"
    if any(w in desc_lower for w in ["union", "union all"]):
        return "UNION"
    if any(w in desc_lower for w in ["recursive", "cte", "with recursive"]):
        return "RECURSIVE_CTE"
    if any(w in desc_lower for w in ["like", "substring", "concat", "string"]):
        return "STRING"
    if any(w in desc_lower for w in ["where", "filter", "not in", "not exists"]):
        return "WHERE"
    return "MISC"


def clean_description(desc):
    """Clean up the description for the practice app statement."""
    # Remove the book promotion line
    desc = re.sub(r"This is the same question as problem.*?\n+", "", desc)
    # Remove the trailing "this is just an example" note
    desc = re.sub(
        r"\n*The dataset you are querying against may have different.*$",
        "",
        desc,
        flags=re.DOTALL,
    )
    return desc.strip()


def build_problem(qdata):
    """Build a practice app problem JSON from DataLemur question data."""
    slug = qdata["slug"]
    title = qdata["title"]
    company = qdata.get("companyName") or qdata.get("company", "")
    difficulty = qdata["difficulty"]
    description = qdata["description"]
    proper_query = qdata.get("properQuery", "")
    runtimes = qdata.get("supportedRuntimes", [])

    # Parse tables and sample data
    tables = parse_tables(description)
    exp_cols, exp_rows = parse_expected(description)

    # Convert reference SQL to MySQL
    reference_sql = pg_to_mysql(proper_query) if proper_query else ""

    # Build the statement markdown
    statement_md = clean_description(description)

    # Build table definitions for the problem
    problem_tables = []
    for t in tables:
        problem_tables.append({
            "sql_name": t["sql_name"],
            "py_name": t["py_name"],
            "columns": t["columns"],
        })

    # Build sample test
    test_data = {}
    for t in tables:
        test_data[t["sql_name"]] = t["sample_rows"]

    tests = []
    if test_data and exp_cols and exp_rows:
        tests.append({
            "name": "sample",
            "kind": "sample",
            "data": test_data,
            "expected": {
                "columns": exp_cols,
                "rows": exp_rows,
            },
        })

    # Determine topic
    topic = guess_topic(title, description)

    # Starter code
    table_names = [t["sql_name"] for t in tables]
    starter_pandas = "import pandas as pd\n\n"
    starter_pandas += f"# input DataFrames: {', '.join(table_names)}\n"
    starter_pandas += "# assign the answer DataFrame to `result`\nresult = ...\n"

    # Check if output needs ordering
    desc_lower = description.lower()
    ordered = any(w in desc_lower for w in ["order by", "sorted by", "in descending order", "in ascending order", "ordered by"])

    problem = {
        "id": f"dl-{slug}",
        "number": 0,
        "title": title,
        "source": "DataLemur",
        "company": company,
        "topic": topic,
        "difficulty": difficulty,
        "statement_md": statement_md,
        "source_files": {},
        "languages": ["sql", "pandas"],
        "tables": problem_tables,
        "ordered": ordered,
        "starter_sql": "-- Write your MySQL query below\n",
        "starter_pandas": starter_pandas,
        "solutions": {"sql": [], "pandas": []},
        "reference_sql": reference_sql,
        "tests": tests,
    }

    return problem


def main():
    dry_run = "--dry-run" in sys.argv
    slugs = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not slugs:
        slugs = ALL_SLUGS

    os.makedirs(PROBLEMS_DIR, exist_ok=True)

    created = 0
    skipped = 0
    errors = 0

    for i, slug in enumerate(slugs):
        out_path = os.path.join(PROBLEMS_DIR, f"dl-{slug}.json")
        if os.path.exists(out_path) and "--force" not in sys.argv:
            print(f"  [{i+1}/{len(slugs)}] SKIP {slug} (exists)")
            skipped += 1
            continue

        print(f"  [{i+1}/{len(slugs)}] Fetching {slug}...", end=" ", flush=True)
        qdata = fetch_question(slug)
        if not qdata:
            print("FAILED")
            errors += 1
            continue

        problem = build_problem(qdata)
        n_tables = len(problem["tables"])
        n_tests = len(problem["tests"])
        has_ref = bool(problem["reference_sql"])

        if dry_run:
            print(f"OK ({n_tables} tables, {n_tests} tests, ref={'yes' if has_ref else 'no'})")
        else:
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(problem, f, indent=2, ensure_ascii=False)
            print(f"SAVED ({n_tables} tables, {n_tests} tests)")
            created += 1

        # Rate limit: be polite
        if i < len(slugs) - 1:
            time.sleep(0.5)

    print(f"\nDone: {created} created, {skipped} skipped, {errors} errors")


if __name__ == "__main__":
    main()
