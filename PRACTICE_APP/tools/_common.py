"""Shared by the command-line tools: import path and problem selection."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def add_selection(ap):
    ap.add_argument("ids", nargs="*", help="problem ids, e.g. lc-1369")
    ap.add_argument("--all", action="store_true", help="every problem file")
    ap.add_argument("--jobs", type=int, default=1, help="problems handled at the same time")
    ap.add_argument("--dir", type=Path, default=config.PROBLEMS_DIR, help="problem folder")


def select(ap, args):
    if bool(args.ids) == args.all:
        ap.error("give problem ids, or --all")
    return sorted(p.stem for p in args.dir.glob("*.json")) if args.all else args.ids


def load(folder, pid):
    return json.loads((folder / f"{pid}.json").read_text(encoding="utf-8"))


def run_each(ids, work, jobs):
    """work(id) -> (ok, text). Prints texts in order; returns the number of failures."""
    def safe(pid):
        try:
            return work(pid)
        except Exception as e:
            return False, f"{pid}: ERROR {type(e).__name__}: {e}"

    failed = 0
    with ThreadPoolExecutor(max(1, jobs)) as pool:
        for ok, text in pool.map(safe, ids):
            print(text, flush=True)
            failed += not ok
    return failed
