"""One-time setup: create the restricted MySQL user lc_runner and config.json.

Needs the root password in the environment variable MYSQL_PWD (never stored):
  PowerShell:  $env:MYSQL_PWD = '...'; python PRACTICE_APP/tools/setup_db.py
Safe to run again: it keeps the password in config.json and re-applies the grants.
"""
import argparse
import os
import secrets
import sys
from pathlib import Path

import mysql.connector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from sql_runner import connect

ACCOUNT = "'lc_runner'@'localhost'"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3306)
    ap.add_argument("--root-user", default="root")
    args = ap.parse_args()
    root_password = os.environ.get("MYSQL_PWD")
    if root_password is None:
        sys.exit("Set the environment variable MYSQL_PWD to the MySQL root password first")

    try:
        password = config.load_mysql_config()["password"]
    except config.ConfigError:
        password = secrets.token_urlsafe(24)

    root = connect({"host": args.host, "port": args.port, "user": args.root_user,
                    "password": root_password})
    try:
        with root.cursor() as cur:
            cur.execute(f"CREATE USER IF NOT EXISTS {ACCOUNT} IDENTIFIED BY %s", (password,))
            cur.execute(f"ALTER USER {ACCOUNT} IDENTIFIED BY %s", (password,))
            cur.execute(f"REVOKE ALL PRIVILEGES, GRANT OPTION FROM {ACCOUNT}")
            cur.execute(rf"GRANT ALL PRIVILEGES ON `lc\_run\_%`.* TO {ACCOUNT}")
    finally:
        root.close()

    cfg = {"host": args.host, "port": args.port, "user": "lc_runner", "password": password}
    config.write_json_atomic(config.CONFIG_PATH, {"mysql": cfg})

    conn = connect(cfg)     # prove that the new account works
    try:
        with conn.cursor() as cur:
            cur.execute("SHOW GRANTS")
            for (grant,) in cur.fetchall():
                print(grant)
    finally:
        conn.close()
    print(f"OK: lc_runner is ready, settings in {config.CONFIG_PATH}")


if __name__ == "__main__":
    try:
        main()
    except mysql.connector.Error as e:
        sys.exit(f"MySQL error: {e}")
