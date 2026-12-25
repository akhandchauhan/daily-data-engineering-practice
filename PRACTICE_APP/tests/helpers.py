"""Shared test set-up. Everything here uses fixtures and temporary folders."""
import json
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
APP = TESTS.parent
FIXTURES = TESTS / "fixtures"
sys.path.insert(0, str(APP))

import sql_runner  # noqa: E402
from judge import run_tests  # noqa: E402


def fixture(pid):
    return json.loads((FIXTURES / f"{pid}.json").read_text(encoding="utf-8"))


def judge_code(pid, language, code, **kw):
    problem = fixture(pid)
    return run_tests(problem, language, code, problem["tests"], **kw)


def scratch_schemas():
    conn = sql_runner.connect()
    try:
        return set(sql_runner.list_scratch_schemas(conn))
    finally:
        conn.close()


class NoLeftovers:
    """Mixin: the test class must not leave scratch schemas behind.

    Other processes (importer, the app itself) may have live ones, so a schema counts as a
    leftover only if it is still there after every run could have finished.
    """
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._before = scratch_schemas()

    @classmethod
    def tearDownClass(cls):
        import time
        super().tearDownClass()
        deadline = time.time() + 15
        while (left := scratch_schemas() - cls._before) and time.time() < deadline:
            time.sleep(0.5)
        assert not left, f"leftover scratch schemas: {left}"
