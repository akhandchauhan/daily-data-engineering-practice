"""Paths and local configuration. config.json holds the restricted MySQL user, never root."""
import json
import os
import tempfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"
PROBLEMS_DIR = APP_DIR / "problems"
WEB_DIR = APP_DIR / "web"
USER_DB = APP_DIR / "data" / "user.db"


class ConfigError(RuntimeError):
    pass


def load_mysql_config() -> dict:
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))["mysql"]
        return {k: cfg[k] for k in ("host", "port", "user", "password")}
    except FileNotFoundError:
        raise ConfigError("config.json is missing: run tools/setup_db.py once") from None
    except (KeyError, TypeError, ValueError) as e:
        raise ConfigError(f"config.json is invalid ({e!r}): run tools/setup_db.py again") from None


def write_json_atomic(path, obj) -> None:
    """Write UTF-8 JSON (indent 1) through a temp file, so readers never see half a file."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.stem, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
