"""Local practice server. Usage: python PRACTICE_APP/server.py [port]   (default 8000)"""
import argparse
import json
import re
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import mysql.connector

import config
from cases import CaseError, build_custom_tests
from judge import ACCEPTED, run_tests
from userdb import DuplicateName, UserDb, blank_overview

MAX_BODY = 2_000_000
MAX_NOTE = 200_000
MAX_LIST_NAME = 80
SHOWN_ROWS = 500
LANGUAGES = ("sql", "pandas")
LOCAL_HOSTS = ("localhost", "127.0.0.1")
CONTENT_TYPES = {   # fixed: on Windows the registry can map .js to text/plain
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
    ".woff2": "font/woff2", ".map": "application/json; charset=utf-8"}


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class ProblemStore:
    """Problem files, read again when they change on disk."""

    def __init__(self, folder):
        self.dir = Path(folder)
        self._cache, self._lock = {}, threading.Lock()

    def all(self):
        with self._lock:
            fresh = {}
            for p in self.dir.glob("*.json"):
                old = self._cache.get(p.stem)
                try:
                    st = p.stat()
                    stamp = (st.st_mtime_ns, st.st_size)
                    if old and old[0] == stamp:
                        fresh[p.stem] = old
                        continue
                    data = json.loads(p.read_text(encoding="utf-8"))
                    if not isinstance(data, dict) or data.get("id") != p.stem:
                        raise ValueError("its id does not match the file name")
                    fresh[p.stem] = (stamp, data)
                except (OSError, ValueError) as e:
                    print(f"skipped {p.name}: {e}", file=sys.stderr)
            self._cache = fresh
            return {k: v[1] for k, v in fresh.items()}

    def get(self, pid):
        # Looking the id up in the listing means it never becomes a path.
        problem = self.all().get(pid) if isinstance(pid, str) else None
        if problem is None:
            raise ApiError(404, "Unknown problem")
        return problem

    def sorted(self):
        def key(p):
            n = p.get("number")
            return not p["id"].startswith("lc-"), n if isinstance(n, int) else 10**9, p["id"]
        return sorted(self.all().values(), key=key)

    def search(self, query):
        """Ids where every word occurs; number matches first, then titles, then statements."""
        words = query.casefold().split()
        hits = []
        for p in self.sorted() if words else []:
            number, title = str(p.get("number", "")), p.get("title", "").casefold()
            text = f"{p['id']} {number} {title} {p.get('statement_md', '')}".casefold()
            if all(w in text for w in words):
                rank = (0 if words == [number] else 1 if number.startswith(words[0])
                        else 2 if all(w in title for w in words) else 3)
                hits.append((rank, len(hits), p["id"]))
        return [h[2] for h in sorted(hits)]


def user_fields(problem, overview):
    e = {**blank_overview(), **overview.get(problem["id"], {})}
    e["status_by_language"] = {lang: e["status_by_language"].get(lang) for lang in problem["languages"]}
    return e


def public_problem(p, overview):
    """What the browser may see before the user asks for a solution."""
    out = {k: v for k, v in p.items() if k not in ("reference_sql", "solutions", "tests")}
    out["tests"] = [t if t["kind"] == "sample" else {"name": t["name"], "kind": t["kind"]}
                    for t in p["tests"]]
    out["custom_cases"] = bool(p.get("reference_sql"))
    return {**out, **user_fields(p, overview)}


def public_result(r):
    """A judge result with very long tables cut; total_rows tells the real length."""
    out = {k: v for k, v in r.items() if k != "kind"}
    for table, cells in (("actual", "diff_cells"), ("expected", "expected_diff_cells")):
        t = out[table]
        if t and len(t["rows"]) > SHOWN_ROWS:
            out[table] = {**t, "rows": t["rows"][:SHOWN_ROWS], "total_rows": len(t["rows"])}
        out[cells] = [c for c in out[cells] if c[0] < SHOWN_ROWS]
    return out


ROUTES = []     # (method, compiled pattern, handler name, has a JSON body)


def route(method, pattern, body=False):
    regex = re.compile(re.sub(r"<(\w+)>", r"(?P<\1>[^/]+)", pattern))

    def register(fn):
        ROUTES.append((method, regex, fn.__name__, body))
        return fn
    return register


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "PracticeApp"
    timeout = 60

    def log_message(self, fmt, *args):
        if self.server.verbose:
            super().log_message(fmt, *args)

    # -- plumbing ----------------------------------------------------------
    def _send(self, status, body, ctype="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _error(self, status, message):
        self.close_connection = True    # the request body may be unread
        self._json(status, {"error": message})

    def _handle(self):
        try:
            self._check_local()
            self._dispatch()
        except ApiError as e:
            self._error(e.status, str(e))
        except CaseError as e:
            self._error(400, str(e))
        except (config.ConfigError, mysql.connector.Error) as e:
            self._error(503, f"MySQL is not available: {e}")
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self._error(500, "Internal error, see the server console")

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = _handle

    def _check_local(self):
        """Refuse DNS-rebinding hosts and requests sent by other websites."""
        name, _, port = self.headers.get("Host", "").partition(":")
        if name.lower() not in LOCAL_HOSTS or (port and not port.isdigit()):
            raise ApiError(403, "Forbidden host")
        origin = self.headers.get("Origin")
        if origin is not None and origin.lower() not in {
                f"http://{h}:{self.server.server_port}" for h in LOCAL_HOSTS}:
            raise ApiError(403, "Forbidden origin")

    def _dispatch(self):
        url = urlsplit(self.path)
        self.query = parse_qs(url.query)
        method = "GET" if self.command == "HEAD" else self.command
        if not url.path.startswith("/api/"):
            if method != "GET":
                raise ApiError(405, "Method not allowed")
            return self._static(unquote(url.path))
        known_path = False
        for m, regex, name, has_body in ROUTES:
            match = regex.fullmatch(url.path)
            if not match:
                continue
            known_path = True
            if m == method:
                args = {k: unquote(v) for k, v in match.groupdict().items()}
                raw = self._read_body(must_be_json=has_body or method == "POST")
                if has_body:
                    args["body"] = self._parse(raw)
                return getattr(self, name)(**args)
        raise ApiError(405, "Method not allowed") if known_path else ApiError(404, "Not found")

    def _read_body(self, must_be_json):
        if must_be_json:
            ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if ctype != "application/json":
                raise ApiError(415, "Content-Type must be application/json")
        if "Transfer-Encoding" in self.headers:
            raise ApiError(411, "Content-Length required")
        length = self.headers.get("Content-Length", "0")
        if not length.isdigit():
            raise ApiError(400, "Bad Content-Length")
        if int(length) > MAX_BODY:
            raise ApiError(413, "Request too large")
        return self.rfile.read(int(length))

    @staticmethod
    def _parse(raw):
        try:
            body = json.loads(raw)
            # A lone surrogate parses but cannot be stored or sent back.
            json.dumps(body, ensure_ascii=False).encode()
        except (ValueError, RecursionError):
            raise ApiError(400, "Body is not valid JSON") from None
        if not isinstance(body, dict):
            raise ApiError(400, "Body must be a JSON object")
        return body

    def _static(self, path):
        root = self.server.web_dir
        rel = path.lstrip("/") or "index.html"
        # ':' covers drive letters and NTFS streams, '\\' Windows separators.
        ok = not any(c in rel for c in ":\\\0") and ".." not in rel.split("/")
        if ok:
            try:
                target = (root / rel).resolve()
                ok = target.is_relative_to(root) and target.is_file()
            except (OSError, ValueError):
                ok = False
        if not ok:
            raise ApiError(404, "Not found")
        self._send(200, target.read_bytes(),
                   CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream"))

    # -- problems ----------------------------------------------------------
    @route("GET", "/api/problems")
    def list_problems(self):
        overview = self.server.user.overview()
        keys = ("id", "number", "title", "topic", "difficulty", "languages")
        self._json(200, [{**{k: p.get(k) for k in keys}, **user_fields(p, overview)}
                         for p in self.server.problems.sorted()])

    @route("GET", "/api/problems/<pid>")
    def get_problem(self, pid):
        self._json(200, public_problem(self.server.problems.get(pid), self.server.user.overview()))

    @route("GET", "/api/solutions/<pid>")
    def get_solutions(self, pid):
        self._json(200, self.server.problems.get(pid).get("solutions") or {"sql": [], "pandas": []})

    @route("GET", "/api/search")
    def search(self):
        self._json(200, self.server.problems.search(self.query.get("q", [""])[0][:200]))

    @route("GET", "/api/progress")
    def progress(self):
        self._json(200, {pid: e["status_by_language"] for pid, e in self.server.user.overview().items()
                         if e["status"]})

    # -- running code ------------------------------------------------------
    def _job(self, body):
        problem = self.server.problems.get(body.get("id"))
        language, code = body.get("language"), body.get("code")
        if language not in LANGUAGES:
            raise ApiError(400, "language must be sql or pandas")
        if language not in problem["languages"]:
            raise ApiError(400, f"This problem has no {language} version")
        if not isinstance(code, str):
            raise ApiError(400, "code must be a string")
        return problem, language, code

    @staticmethod
    def _ready(tests):
        if not tests:
            raise ApiError(409, "This problem has no tests to run")
        if any(t.get("expected") is None for t in tests):
            raise ApiError(409, "Expected results are missing: run tools/build_expected.py")
        return tests

    @route("POST", "/api/run", body=True)
    def run(self, body):
        problem, language, code = self._job(body)
        with self.server.slots:
            if body.get("cases") is None:
                tests = self._ready([t for t in problem["tests"] if t["kind"] == "sample"])
            else:
                tests = build_custom_tests(problem, body["cases"])
            out = run_tests(problem, language, code, tests)
        self._json(200, {"verdict": out["verdict"],
                         "results": [public_result(r) for r in out["results"]]})

    @route("POST", "/api/submit", body=True)
    def submit(self, body):
        problem, language, code = self._job(body)
        tests = self._ready(problem["tests"])
        with self.server.slots:
            out = run_tests(problem, language, code, tests, stop_on_fail=True)
        results, verdict = out["results"], out["verdict"]
        passed = sum(r["verdict"] == ACCEPTED for r in results)
        runtime = sum(r["runtime_ms"] for r in results)
        sid = self.server.user.add_submission(problem["id"], language, code, verdict,
                                              passed, len(tests), runtime)
        self._json(200, {"submission_id": sid, "verdict": verdict, "passed": passed,
                         "total": len(tests), "runtime_ms": runtime,
                         "failed": None if verdict == ACCEPTED else public_result(results[-1])})

    @route("GET", "/api/submissions/<pid>")
    def list_submissions(self, pid):
        self.server.problems.get(pid)
        self._json(200, self.server.user.submissions(pid))

    @route("GET", "/api/submission/<sid>")
    def get_submission(self, sid):
        row = self.server.user.submission(self._int(sid))
        if row is None:
            raise ApiError(404, "Unknown submission")
        self._json(200, row)

    # -- notes, stars, lists, stats ----------------------------------------
    @staticmethod
    def _int(text):
        if not re.fullmatch(r"[0-9]{1,15}", text):
            raise ApiError(404, "Not found")
        return int(text)

    @route("GET", "/api/notes/<pid>")
    def get_note(self, pid):
        self.server.problems.get(pid)
        self._json(200, self.server.user.note(pid))

    @route("PUT", "/api/notes/<pid>", body=True)
    def put_note(self, pid, body):
        self.server.problems.get(pid)
        text = body.get("text")
        if not isinstance(text, str) or len(text) > MAX_NOTE:
            raise ApiError(400, f"text must be a string of at most {MAX_NOTE} characters")
        self._json(200, self.server.user.set_note(pid, text))

    @route("PUT", "/api/star/<pid>", body=True)
    def put_star(self, pid, body):
        self.server.problems.get(pid)
        if not isinstance(body.get("starred"), bool):
            raise ApiError(400, "starred must be true or false")
        self.server.user.set_star(pid, body["starred"])
        self._json(200, {"starred": body["starred"]})

    def _list_name(self, body):
        name = body.get("name")
        name = " ".join(name.split()) if isinstance(name, str) else ""
        if not 1 <= len(name) <= MAX_LIST_NAME:
            raise ApiError(400, f"name must have 1 to {MAX_LIST_NAME} characters")
        if name.casefold() == "starred":
            raise ApiError(409, "Starred is a built-in list")
        return name

    def _send_list(self, status, list_id):
        self._json(status, next(x for x in self.server.user.lists() if x["id"] == list_id))

    @route("GET", "/api/lists")
    def get_lists(self):
        self._json(200, self.server.user.lists())

    @route("POST", "/api/lists", body=True)
    def post_list(self, body):
        name = self._list_name(body)
        try:
            self._send_list(201, self.server.user.add_list(name))
        except DuplicateName:
            raise ApiError(409, f"There is already a list named {name!r}") from None

    @route("PUT", "/api/lists/<lid>", body=True)
    def put_list(self, lid, body):
        lid, name = self._int(lid), self._list_name(body)
        try:
            found = self.server.user.rename_list(lid, name)
        except DuplicateName:
            raise ApiError(409, f"There is already a list named {name!r}") from None
        if not found:
            raise ApiError(404, "Unknown list")
        self._send_list(200, lid)

    @route("DELETE", "/api/lists/<lid>")
    def delete_list(self, lid):
        if not self.server.user.delete_list(self._int(lid)):
            raise ApiError(404, "Unknown list")
        self._json(200, {"deleted": True})

    @route("PUT", "/api/lists/<lid>/problems/<pid>")
    def put_list_item(self, lid, pid):
        self.server.problems.get(pid)
        self._set_item(lid, pid, True)

    @route("DELETE", "/api/lists/<lid>/problems/<pid>")
    def delete_list_item(self, lid, pid):
        self._set_item(lid, pid, False)

    def _set_item(self, lid, pid, present):
        lid = self._int(lid)
        if not self.server.user.set_list_item(lid, pid, present):
            raise ApiError(404, "Unknown list")
        self._send_list(200, lid)

    @route("GET", "/api/stats")
    def stats(self):
        overview = self.server.user.overview()
        levels = {d: {"solved": 0, "total": 0} for d in ("Easy", "Medium", "Hard")}
        solved = total = 0
        for p in self.server.problems.all().values():
            level = levels.setdefault(p.get("difficulty") or "Unknown", {"solved": 0, "total": 0})
            done = overview.get(p["id"], {}).get("status") == "solved"
            level["total"] += 1
            level["solved"] += done
            total += 1
            solved += done
        calendar, streak = self.server.user.activity()
        self._json(200, {"solved": solved, "total": total, "by_difficulty": levels,
                         "streak": streak, "calendar": calendar})


class PracticeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"   # on Windows it would share a busy port

    def __init__(self, port=8000, problems_dir=config.PROBLEMS_DIR, user_db=config.USER_DB,
                 web_dir=config.WEB_DIR, verbose=False):
        super().__init__(("127.0.0.1", port), Handler)
        self.problems = ProblemStore(problems_dir)
        self.user = UserDb(user_db)
        self.web_dir = Path(web_dir).resolve()
        self.verbose = verbose
        self.slots = threading.BoundedSemaphore(2)


def main():
    ap = argparse.ArgumentParser(description="Local SQL/pandas practice server")
    ap.add_argument("port", nargs="?", type=int, default=8000)
    ap.add_argument("--user-db", type=Path, default=config.USER_DB, help="SQLite file with your progress")
    ap.add_argument("--verbose", action="store_true", help="log every request")
    args = ap.parse_args()
    try:
        server = PracticeServer(args.port, user_db=args.user_db, verbose=args.verbose)
    except OSError as e:
        sys.exit(f"Cannot listen on port {args.port}: {e}")
    try:
        from sql_runner import sweep_stale
        left = sweep_stale()
        if left:
            print(f"Dropped {len(left)} leftover scratch schema(s)")
    except (config.ConfigError, mysql.connector.Error) as e:
        print(f"Warning, SQL will not work: {e}")
    print(f"Practice app: http://localhost:{args.port}   (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
