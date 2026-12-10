"""Engine, sessions and migrations. SES_DATABASE_URL picks the database; default is SQLite in the repo root
(laptop demo). PostgreSQL in docker-compose uses e.g. postgresql+psycopg://ses:ses@db/ses (M1-01).

The schema is created only by Alembic migrations (infrastructure/migrations), never by create_all, so the
laptop and the server always have the same tables.
"""
import os
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = ROOT / "infrastructure" / "migrations" / "alembic.ini"


def database_url() -> str:
    """SES_DATABASE_URL; otherwise SQLite in the repo root, or in /tmp on Vercel (read-only code directory;
    /tmp does not survive a cold start, so set SES_DATABASE_URL to PostgreSQL for a real deployment)."""
    url = os.environ.get("SES_DATABASE_URL") or os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if url:
        return normalize_url(url)
    return "sqlite:////tmp/ses.sqlite" if os.environ.get("VERCEL") else f"sqlite:///{ROOT / 'ses.sqlite'}"


def normalize_url(url: str) -> str:
    """Hosted PostgreSQL (Neon, Vercel, Heroku-style) gives postgres:// or postgresql://; use the psycopg driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str | None = None) -> Engine:
    url = url or database_url()
    engine = create_engine(url)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _sqlite_fk(dbapi_conn, _):  # SQLite ignores foreign keys unless asked
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return engine


def alembic_config(url: str | None = None):
    from alembic.config import Config
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_INI.parent))
    cfg.set_main_option("sqlalchemy.url", url or database_url())
    return cfg


def migrate(url: str | None = None, revision: str = "head"):
    """Bring the database to `revision` (default: latest). "base" downgrades to an empty database."""
    if revision == "base":
        return downgrade(url, "base")
    from alembic import command
    command.upgrade(alembic_config(url), revision)


def downgrade(url: str | None = None, revision: str = "base"):
    """Undo migrations down to `revision` ("base" drops every table the migrations created)."""
    from alembic import command
    command.downgrade(alembic_config(url), revision)


class Database:
    def __init__(self, url: str | None = None):
        self.url = url or database_url()
        self.engine = make_engine(self.url)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def migrate(self):
        migrate(self.url)
        return self

    @contextmanager
    def session(self) -> Session:
        s = self.sessions()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()
