"""Gera um primeiro lote fictício com referência estável, sob demanda."""
from src.growth.connection import engine, lock_writes
from src.growth.service import as_json
from src.growth.simulation import run


def main():
    with engine().begin() as connection:
        lock_writes(connection)
        result = run(connection, "manual:seed-v1")
    print(as_json(result))


if __name__ == "__main__":
    main()
