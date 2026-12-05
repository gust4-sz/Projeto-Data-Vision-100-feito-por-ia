from alembic import context

from src.growth.connection import engine
from src.growth.schema import metadata

if context.is_offline_mode():
    raise RuntimeError("Execute as migrações com uma conexão ao banco.")
with engine().connect() as connection:
    context.configure(connection=connection, target_metadata=metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
