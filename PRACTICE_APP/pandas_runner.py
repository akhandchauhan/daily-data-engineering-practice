"""Parent side of the pandas sandbox: one fresh, isolated Python process per test."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from judge import RUNTIME_ERROR, TLE

SANDBOX = Path(__file__).resolve().parent / "sandbox_pandas.py"
TIME_LIMIT_S = 10.0
STARTUP_ALLOWANCE_S = 20.0   # importing pandas is not charged to the user's code
_ENV_KEEP = ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "COMSPEC", "NUMBER_OF_PROCESSORS",
             "PROCESSOR_ARCHITECTURE", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "HOME", "LANG")


def run_pandas(tables, data, code, derive=False, time_limit=TIME_LIMIT_S):
    payload = json.dumps({"tables": tables, "data": data, "code": code,
                          "derive": derive, "time_limit": time_limit}).encode()
    env = {k: os.environ[k] for k in _ENV_KEEP if k in os.environ}   # no MYSQL_PWD etc.
    with tempfile.TemporaryDirectory(prefix="lc_pd_", ignore_cleanup_errors=True) as tmp:
        # Files instead of pipes: a grandchild holding a pipe open cannot block us.
        fin, fout, ferr = (os.path.join(tmp, n) for n in ("in", "out", "err"))
        Path(fin).write_bytes(payload)
        work = os.path.join(tmp, "work")
        os.mkdir(work)
        with open(fin, "rb") as i, open(fout, "wb") as o, open(ferr, "wb") as e:
            proc = subprocess.Popen([sys.executable, "-I", str(SANDBOX)], stdin=i, stdout=o,
                                    stderr=e, cwd=work, env=env,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                proc.wait(time_limit + STARTUP_ALLOWANCE_S)
            except subprocess.TimeoutExpired:   # stuck in C code, its own watchdog cannot run
                return _fail(TLE, f"Stopped after {time_limit:g} s", round(time_limit * 1000))
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        try:
            return json.loads(Path(fout).read_bytes())
        except ValueError:
            err = Path(ferr).read_text("utf-8", "replace").strip()[-1500:]
            return _fail(RUNTIME_ERROR, f"Python exited with code {proc.returncode} "
                                        f"before giving a result. {err}".strip(), 0)


def _fail(verdict, message, ms):
    return {"verdict": verdict, "message": message, "line": None, "runtime_ms": ms,
            "actual": None, "stdout": ""}
