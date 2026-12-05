"""Aplica regras TOML à configuração persistente da simulação."""
import argparse
import json
import tomllib
from pathlib import Path

from src.growth.connection import engine, lock_writes
from src.growth.simulation import configure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    with args.file.open("rb") as config:
        values = tomllib.load(config)
    if set(values) != {"simulation"} or not isinstance(values["simulation"], dict):
        parser.error("Inclua uma seção [simulation] no arquivo TOML.")
    with engine().begin() as connection:
        lock_writes(connection)
        settings = configure(connection, values["simulation"])
    print(json.dumps(settings, indent=2))


if __name__ == "__main__":
    main()
