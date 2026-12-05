from alembic import context

from pathlib import Path

from src.growth.connection import engine
from src.growth.schema import metadata

if context.is_offline_mode():
    raise RuntimeError("Execute as migrações com uma conexão ao banco.")
database = engine()
if database.dialect.name == "sqlite" and database.url.database not in (None, "", ":memory:"):
    Path(database.url.database).parent.mkdir(parents=True, exist_ok=True)
with database.connect() as connection:
    context.configure(connection=connection, target_metadata=metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
