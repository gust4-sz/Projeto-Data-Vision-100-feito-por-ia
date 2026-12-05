"""Conexões para a base operacional, independente do SQLite legado."""
import os
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine, event, update
from sqlalchemy.engine import URL

from .schema import simulation

ROOT = Path(__file__).resolve().parents[2]


def backup_dir():
    return Path(os.getenv("DATAVISION_BACKUP_DIR") or ROOT / "backups").resolve()


def database_url():
    configured = os.getenv("DATAVISION_DATABASE_URL")
    if configured:
        return configured.replace("postgresql://", "postgresql+psycopg://", 1) if configured.startswith("postgresql://") else configured
    directory = Path(os.getenv("DATAVISION_DATA_DIR") or ROOT / "database").resolve()
    return URL.create("sqlite", database=str(directory / "growth.sqlite3"))


@lru_cache(maxsize=4)
def connect(url):
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def configure_sqlite(connection, _record):
            connection.execute("PRAGMA busy_timeout = 10000")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA journal_mode = WAL")
    return engine


def engine():
    return connect(database_url())


def lock_writes(connection, changed=True):
    """Coordena alterações operacionais, também entre processos e réplicas."""
    result = connection.execute(update(simulation).where(simulation.c.id == 1)
                                .values(revision=simulation.c.revision + int(changed)))
    if result.rowcount != 1:
        raise RuntimeError("Execute as migrações da base operacional.")
