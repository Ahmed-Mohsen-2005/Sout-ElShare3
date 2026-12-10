"""Alembic environment: targets the tables in services/api/app/db/models.py."""
from alembic import context

from services.api.app.db.models import Base
from services.api.app.db.session import database_url, make_engine

config = context.config
url = config.get_main_option("sqlalchemy.url") or database_url()


def run_offline():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online():
    with make_engine(url).connect() as conn:
        # batch mode lets ALTER TABLE migrations run on SQLite too
        context.configure(connection=conn, target_metadata=Base.metadata, render_as_batch=True, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


run_offline() if context.is_offline_mode() else run_online()
