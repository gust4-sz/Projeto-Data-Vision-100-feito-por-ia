"""Mede agregações em SQLite isolado, sem ler ou alterar o banco de trabalho."""
import argparse
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from src.growth.analytics import overview
from src.growth.connection import connect
from src.growth.schema import categories, metadata, products, sale_items, sales, sellers
from src.growth.service import put


def benchmark(size, directory):
    database = connect("sqlite:///" + (directory / f"benchmark-{size}.sqlite3").as_posix())
    try:
        metadata.create_all(database)
        with database.begin() as connection:
            category_id = put(connection, categories, name="Hardware")
            seller = put(connection, sellers, name="Vendedor fictício", code="SIM-BENCH")
            product_ids = [put(connection, products, sku=f"BENCH-{i}", name=f"Produto {i}", category_id=category_id)
                           for i in range(20)]
            for start in range(1, size + 1, 10000):
                batch = range(start, min(start + 10000, size + 1))
                connection.execute(sales.insert(), [
                    {"id": item, "reference": f"benchmark:{item}", "seller_id": seller,
                     "sale_date": date(2026, item % 12 + 1, item % 27 + 1), "source": "simulation",
                     "status": "completed"} for item in batch
                ])
                connection.execute(sale_items.insert(), [
                    {"sale_id": item, "product_id": product_ids[item % 20], "quantity": 1,
                     "unit_price": 10000, "unit_cost": 6000, "discount": 0, "total_price": 10000,
                     "product_name": f"Produto {item % 20}", "seller_name": "Vendedor fictício",
                     "category_name": "Hardware"} for item in batch
                ])
        with database.connect() as connection:
            june = {"start": "2026-06-01", "end": "2026-06-30"}
            for label, query in (("Base inteira", {}), ("Junho", june), ("Junho + anterior", {**june, "compare": "previous"})):
                before = perf_counter()
                result = overview(connection, query)
                assert result["count"] == size if not query else 0 < result["count"] < size
                print(f"{size:>9} linhas | {label:17} | "
                      f"{(perf_counter() - before) * 1000:8.1f} ms", flush=True)
    finally:
        database.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sizes", nargs="*", type=int, default=[1000, 10000, 100000])
    options = parser.parse_args()
    if any(not 20 <= size <= 2_000_000 for size in options.sizes):
        parser.error("Informe tamanhos entre 20 e 2.000.000 para o ensaio isolado.")
    with TemporaryDirectory(prefix=".pytest-growth-benchmark-", dir=Path.cwd()) as temp:
        for size in options.sizes:
            benchmark(size, Path(temp))
