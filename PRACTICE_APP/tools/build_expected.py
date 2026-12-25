"""Fill `expected` of every test by running reference_sql.

  python PRACTICE_APP/tools/build_expected.py lc-1369 lc-185
  python PRACTICE_APP/tools/build_expected.py --all --jobs 4
  python PRACTICE_APP/tools/build_expected.py --all --check     (writes nothing)

One line per problem; exit code 1 if any problem failed (with --check: or is out of date).
Several processes may run at once as long as they work on different ids. A problem with
any failing test is not written.
"""
import argparse
import sys

import _common
from config import write_json_atomic
from judge import ACCEPTED, compare
from sql_runner import SqlRunner


def build(folder, pid, check):
    problem = _common.load(folder, pid)
    sql = (problem.get("reference_sql") or "").strip()
    if not sql:
        return False, f"{pid}: ERROR no reference_sql"
    if not problem.get("tests"):
        return False, f"{pid}: ERROR no tests"
    errors, filled, changed = [], 0, []
    with SqlRunner() as runner:
        for t in problem["tests"]:
            r = runner.run(problem["tables"], t["data"], sql)
            if r["verdict"] != ACCEPTED:
                errors.append(f"[{t['name']}] {r['verdict']}: {r['message']}")
                continue
            old = t.get("expected")
            if old is None:
                filled += 1
            elif not compare(old, r["actual"], bool(problem.get("ordered")))["ok"]:
                changed.append(t["name"])
            t["expected"] = r["actual"]
    if errors:
        return False, f"{pid}: ERROR " + " | ".join(errors)
    summary = f"{len(problem['tests'])} tests, {filled} without expected, {len(changed)} different"
    if changed:
        summary += f" ({', '.join(changed)})"
    if check:
        ok = not filled and not changed
        return ok, f"{pid}: {'OK' if ok else 'OUT OF DATE'} {summary}"
    write_json_atomic(folder / f"{pid}.json", problem)
    return True, f"{pid}: OK {summary}, written"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _common.add_selection(ap)
    ap.add_argument("--check", action="store_true", help="report only, write nothing")
    args = ap.parse_args()
    ids = _common.select(ap, args)
    sys.exit(bool(_common.run_each(ids, lambda i: build(args.dir, i, args.check), args.jobs)))


if __name__ == "__main__":
    main()
