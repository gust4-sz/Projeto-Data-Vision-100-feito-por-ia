"""Backups periódicos com verificação e publicação atômica do arquivo."""
import argparse
import logging
import os
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
from uuid import uuid4

from sqlalchemy.engine import make_url

from src.growth.connection import backup_dir, database_url
from src.growth.service import integer

LOGGER = logging.getLogger(__name__)


def sqlite_backup(source, destination):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(destination)) as copy:
            src.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise RuntimeError("O SQLite copiado falhou na verificação de integridade.")


def postgres_backup(url, destination):
    environment = {**os.environ}
    for key, value in (("PGHOST", url.host), ("PGPORT", url.port), ("PGUSER", url.username),
                       ("PGPASSWORD", url.password), ("PGDATABASE", url.database)):
        if value is not None:
            environment[key] = str(value)
    if "sslmode" in url.query:
        environment["PGSSLMODE"] = str(url.query["sslmode"])
    for args in (["pg_dump", "--no-password", "--format=custom", "--file", str(destination)],
                 ["pg_restore", "--list", str(destination)]):
        result = subprocess.run(args, env=environment, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=3600, check=False)
        if result.returncode:
            raise RuntimeError("O backup PostgreSQL ou a leitura do catálogo falhou.")


def backup(directory, url=None):
    url = make_url(url or database_url())
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    kind = url.get_backend_name()
    if kind not in {"sqlite", "postgresql"}:
        raise ValueError("Banco não suportado pelo backup.")
    extension = "sqlite3" if kind == "sqlite" else "dump"
    result = directory / f"growth-{stamp}-{uuid4().hex[:10]}.{extension}"
    temporary = result.with_suffix(".partial")
    descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    try:
        if kind == "sqlite":
            sqlite_backup(Path(url.database), temporary)
        else:
            postgres_backup(url, temporary)
        temporary.replace(result)
    finally:
        temporary.unlink(missing_ok=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=backup_dir() / "database")
    parser.add_argument("--every-hours", type=int)
    args = parser.parse_args()
    if args.every_hours is not None:
        integer(args.every_hours, "Intervalo em horas", 1, 168)
    while True:
        try:
            print(backup(args.directory), flush=True)
        except (OSError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as error:
            LOGGER.error("Backup operacional falhou (%s).", type(error).__name__)
            if args.every_hours is None:
                raise SystemExit(1) from None
        if args.every_hours is None:
            return
        sleep(args.every_hours * 3600)


if __name__ == "__main__":
    main()
