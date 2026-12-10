"""Database backup and restore (task M1-22, blueprint 12.4 "backups with restore tests").

    python -m services.api.app.db.backup backup  <file>   # SES_DATABASE_URL (default: SQLite ses.sqlite)
    python -m services.api.app.db.backup restore <file>

SQLite uses the online backup API (consistent while the app runs). PostgreSQL uses pg_dump / pg_restore in
custom format; the client tools must match the server's major version. Restore replaces the target's data.
"""
import os
import shutil
import sqlite3
import subprocess
import sys
from urllib.parse import urlparse

from .session import database_url


def _sqlite_path(url: str) -> str:
    return url.split("sqlite:///", 1)[1]


def _pg_args(url: str):
    u = urlparse(url.replace("postgresql+psycopg", "postgresql"))
    env = {**os.environ, "PGPASSWORD": u.password or ""}
    args = ["-h", u.hostname or "localhost", "-p", str(u.port or 5432), "-U", u.username or "postgres"]
    return args, (u.path or "/").lstrip("/"), env


def _major(text: str) -> int:
    import re
    return int(re.search(r"(\d+)", text).group(1))


def pg_versions(url: str) -> tuple[int, int]:
    """(client tools major, server major)."""
    from sqlalchemy import create_engine, text
    out = subprocess.run(["pg_dump", "--version"], capture_output=True, text=True, check=True).stdout
    client = _major(out.split("(PostgreSQL)", 1)[-1])  # "pg_dump (PostgreSQL) 18.6 (Ubuntu ...)"
    with create_engine(url).connect() as conn:
        server = int(conn.execute(text("SHOW server_version_num")).scalar()) // 10000
    return client, server


def _check_pg_tools(url: str):
    if not shutil.which("pg_dump") or not shutil.which("pg_restore"):
        raise RuntimeError("pg_dump / pg_restore not found: install the PostgreSQL client tools")
    client, server = pg_versions(url)
    if client != server:
        raise RuntimeError(f"PostgreSQL client tools are version {client} but the server is {server}; "
                           f"use matching tools (e.g. run them in a postgres:{server} container)")


def backup(path: str, url: str | None = None) -> str:
    url = url or database_url()
    if url.startswith("sqlite"):
        with sqlite3.connect(_sqlite_path(url)) as src, sqlite3.connect(path) as dst:
            src.backup(dst)
    elif url.startswith("postgresql"):
        _check_pg_tools(url)
        args, db, env = _pg_args(url)
        subprocess.run(["pg_dump", *args, "-Fc", "-f", path, db], check=True, env=env)
    else:
        raise ValueError(f"Unsupported database URL for backup: {url.split(':')[0]}")
    return path


def restore(path: str, url: str | None = None):
    url = url or database_url()
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    if url.startswith("sqlite"):
        with sqlite3.connect(path) as src, sqlite3.connect(_sqlite_path(url)) as dst:
            src.backup(dst)
    elif url.startswith("postgresql"):
        _check_pg_tools(url)
        args, db, env = _pg_args(url)
        subprocess.run(["pg_restore", *args, "--clean", "--if-exists", "--no-owner", "-d", db, path], check=True, env=env)
    else:
        raise ValueError(f"Unsupported database URL for restore: {url.split(':')[0]}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("backup", "restore"):
        sys.exit(__doc__)
    (backup if sys.argv[1] == "backup" else restore)(sys.argv[2])
    print(f"{sys.argv[1]}: {sys.argv[2]}")
