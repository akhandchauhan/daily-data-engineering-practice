"""Run the user's own solutions (solutions.sql and solutions.pandas) on every test.

  python PRACTICE_APP/tools/check_problem.py lc-1369 lc-185
  python PRACTICE_APP/tools/check_problem.py --all --jobs 2

One line per solution, then one per failing test. Notebook cells need no `result =`: the
last printed or evaluated DataFrame/Series is judged. Exit code 1 if anything failed.
"""
import argparse
import sys

import _common
from judge import ACCEPTED, run_tests


def check(folder, pid):
    problem = _common.load(folder, pid)
    missing = [t["name"] for t in problem["tests"] if t.get("expected") is None]
    if missing or not problem["tests"]:
        return False, f"{pid}: ERROR no expected result for {missing or 'any test'}: run build_expected.py"
    lines, ok = [], True
    for language in ("sql", "pandas"):
        for s in (problem.get("solutions") or {}).get(language) or []:
            out = run_tests(problem, language, s["code"], problem["tests"], derive=True)
            passed = sum(r["verdict"] == ACCEPTED for r in out["results"])
            lines.append(f"{pid} {language} {s['label']}: {out['verdict']} "
                         f"({passed}/{len(out['results'])} tests)")
            ok = ok and out["verdict"] == ACCEPTED
            for r in out["results"]:
                if r["verdict"] != ACCEPTED:
                    where = f" (line {r['line']})" if r["line"] else ""
                    lines.append(f"    [{r['name']}] {r['verdict']}: {r['message']}{where}")
    return ok, "\n".join(lines) or f"{pid}: no solutions"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _common.add_selection(ap)
    args = ap.parse_args()
    ids = _common.select(ap, args)
    sys.exit(bool(_common.run_each(ids, lambda i: check(args.dir, i), args.jobs)))


if __name__ == "__main__":
    main()
