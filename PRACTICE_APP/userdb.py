"""User state in SQLite: submissions, notes, stars, custom lists. All times are local."""
import datetime as dt
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, problem_id TEXT NOT NULL, language TEXT NOT NULL,
  code TEXT NOT NULL, verdict TEXT NOT NULL, passed INTEGER NOT NULL, total INTEGER NOT NULL,
  runtime_ms INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS submissions_problem ON submissions (problem_id, id);
CREATE TABLE IF NOT EXISTS notes (
  problem_id TEXT PRIMARY KEY, text TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stars (problem_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS lists (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS list_items (
  list_id INTEGER NOT NULL REFERENCES lists (id) ON DELETE CASCADE,
  problem_id TEXT NOT NULL, PRIMARY KEY (list_id, problem_id));
"""
SUMMARY = "id, problem_id, language, verdict, passed, total, runtime_ms, created_at"


class DuplicateName(ValueError):
    pass


class UserDb:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._open() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _open(self):
        """A connection per call (requests run in threads): commit, or roll back; then close."""
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _now():
        return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # -- submissions
    def add_submission(self, problem_id, language, code, verdict, passed, total, runtime_ms):
        with self._open() as db:
            return db.execute(
                "INSERT INTO submissions (problem_id, language, code, verdict, passed, total,"
                " runtime_ms, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (problem_id, language, code, verdict, passed, total, runtime_ms, self._now())).lastrowid

    def submissions(self, problem_id):
        with self._open() as db:
            return [dict(r) for r in db.execute(
                f"SELECT {SUMMARY} FROM submissions WHERE problem_id = ? ORDER BY id DESC", (problem_id,))]

    def submission(self, submission_id):
        with self._open() as db:
            row = db.execute(f"SELECT {SUMMARY}, code FROM submissions WHERE id = ?",
                             (submission_id,)).fetchone()
            return dict(row) if row else None

    def overview(self):
        """{problem_id: {starred, accepted, submitted, last_solved, lists, status, status_by_language}}"""
        out = {}

        def entry(pid):
            return out.setdefault(pid, blank_overview())

        with self._open() as db:
            for r in db.execute(
                    "SELECT problem_id, language, COUNT(*) AS n, SUM(verdict = 'Accepted') AS ok,"
                    " MAX(CASE WHEN verdict = 'Accepted' THEN created_at END) AS solved"
                    " FROM submissions GROUP BY problem_id, language"):
                e = entry(r["problem_id"])
                e["submitted"] += r["n"]
                e["accepted"] += r["ok"]
                e["last_solved"] = max(filter(None, (e["last_solved"], r["solved"])), default=None)
                e["status_by_language"][r["language"]] = "solved" if r["ok"] else "attempted"
                e["status"] = "solved" if e["accepted"] else "attempted"
            for r in db.execute("SELECT problem_id FROM stars"):
                entry(r["problem_id"])["starred"] = True
            for r in db.execute("SELECT list_id, problem_id FROM list_items ORDER BY list_id"):
                entry(r["problem_id"])["lists"].append(r["list_id"])
        return out

    def activity(self):
        """({day: submissions} for the last 365 days, current streak in days).

        A day counts when something was submitted; the streak survives until a whole day is missed.
        """
        with self._open() as db:
            days = dict(tuple(r) for r in db.execute(
                "SELECT substr(created_at, 1, 10), COUNT(*) FROM submissions GROUP BY 1 ORDER BY 1"))
        today, one = dt.date.fromisoformat(self._now()[:10]), dt.timedelta(days=1)
        day = today if today.isoformat() in days else today - one
        streak = 0
        while day.isoformat() in days:
            streak += 1
            day -= one
        first = (today - 364 * one).isoformat()
        return {d: n for d, n in days.items() if d >= first}, streak

    # -- notes and stars
    def note(self, problem_id):
        with self._open() as db:
            row = db.execute("SELECT text, updated_at FROM notes WHERE problem_id = ?",
                             (problem_id,)).fetchone()
            return dict(row) if row else {"text": "", "updated_at": None}

    def set_note(self, problem_id, text):
        with self._open() as db:
            if text:
                db.execute("INSERT INTO notes VALUES (?,?,?) ON CONFLICT (problem_id) DO UPDATE"
                           " SET text = excluded.text, updated_at = excluded.updated_at",
                           (problem_id, text, self._now()))
            else:
                db.execute("DELETE FROM notes WHERE problem_id = ?", (problem_id,))
        return self.note(problem_id)

    def set_star(self, problem_id, starred):
        with self._open() as db:
            db.execute("INSERT OR IGNORE INTO stars VALUES (?)" if starred
                       else "DELETE FROM stars WHERE problem_id = ?", (problem_id,))

    # -- lists
    def lists(self):
        with self._open() as db:
            out = {r["id"]: {"id": r["id"], "name": r["name"], "problems": []}
                   for r in db.execute("SELECT id, name FROM lists ORDER BY name COLLATE NOCASE")}
            for r in db.execute("SELECT list_id, problem_id FROM list_items ORDER BY rowid"):
                out[r["list_id"]]["problems"].append(r["problem_id"])
        return list(out.values())

    def add_list(self, name):
        try:
            with self._open() as db:
                return db.execute("INSERT INTO lists (name) VALUES (?)", (name,)).lastrowid
        except sqlite3.IntegrityError:
            raise DuplicateName(name) from None

    def rename_list(self, list_id, name):
        try:
            with self._open() as db:
                return db.execute("UPDATE lists SET name = ? WHERE id = ?", (name, list_id)).rowcount > 0
        except sqlite3.IntegrityError:
            raise DuplicateName(name) from None

    def delete_list(self, list_id):
        with self._open() as db:
            return db.execute("DELETE FROM lists WHERE id = ?", (list_id,)).rowcount > 0

    def set_list_item(self, list_id, problem_id, present):
        """False if the list does not exist."""
        with self._open() as db:
            if not db.execute("SELECT 1 FROM lists WHERE id = ?", (list_id,)).fetchone():
                return False
            db.execute("INSERT OR IGNORE INTO list_items VALUES (?,?)" if present else
                       "DELETE FROM list_items WHERE list_id = ? AND problem_id = ?", (list_id, problem_id))
            return True


def blank_overview():
    return {"starred": False, "accepted": 0, "submitted": 0, "last_solved": None, "lists": [],
            "status": None, "status_by_language": {}}
