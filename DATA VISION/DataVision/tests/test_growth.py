from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from random import Random
from threading import Barrier
from uuid import uuid4
import asyncio
import os

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema
from sqlalchemy.exc import IntegrityError

from scripts.backup_growth import backup
from src import web
from src.growth import analytics, service, simulation
from src.growth.connection import connect, engine, lock_writes
from src.growth.migration import migrate
from src.growth.schema import categories, generation_logs, inventory, inventory_movements, price_history, products, sale_items, sales, sellers

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "testing-admin-token-with-more-than-32-characters"


@pytest.fixture(params=["sqlite", *(["postgresql"] if os.getenv("DATAVISION_TEST_POSTGRES_URL") else [])])
def growth_db(tmp_path, monkeypatch, request):
    owner = schema = None
    if request.param == "postgresql":
        target = make_url(os.environ["DATAVISION_TEST_POSTGRES_URL"])
        if target.get_backend_name() != "postgresql":
            raise ValueError("Use um PostgreSQL de teste isolado.")
        owner = connect(target)
        schema = "datavision_test_" + uuid4().hex
        with owner.begin() as connection:
            connection.execute(CreateSchema(schema))
        url = target.update_query_dict({"options": "-csearch_path=" + schema})
        monkeypatch.setenv("DATAVISION_DATABASE_URL", url.render_as_string(hide_password=False))
    else:
        path = tmp_path / "growth.sqlite3"
        monkeypatch.setenv("DATAVISION_DATABASE_URL", "sqlite:///" + path.as_posix())
    configuration = Config(str(ROOT / "alembic.ini"))
    database = engine()
    try:
        command.upgrade(configuration, "head")
        yield database
    finally:
        database.dispose()
        if owner is not None:
            with owner.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))


def create_fixture(connection, stock=2):
    category = service.named(connection, categories, {"name": "Informática"})
    seller = service.named(connection, sellers, {"name": "Ana", "code": "1"})
    product = service.create_product(connection, {
        "name": "Mouse", "sku": "MS-1", "category_id": category, "quantity": stock,
        "sale_price": "80.10", "cost_price": "45.01",
    })
    return seller, product


def sale_payload(seller, product, ref, quantity=1):
    return {"seller_id": seller, "reference": ref, "items": [
        {"product_id": product, "quantity": quantity, "discount": "0.03"},
    ]}


def test_checkout_is_idempotent_and_snapshots_historical_values(growth_db):
    with growth_db.begin() as connection:
        seller, product = create_fixture(connection)
        purchase = sale_payload(seller, product, "first", 2)
        first = service.record_sale(connection, purchase)
        assert service.record_sale(connection, purchase) == first
        service.edit_product(connection, product, {"sale_price": "100.25", "name": "Novo mouse", "active": False})
        assert connection.scalar(select(inventory.c.quantity)) == 0
        movement = connection.execute(select(inventory_movements.c.quantity).order_by(inventory_movements.c.id))
        assert list(movement.scalars()) == [2, -2]
        assert connection.scalar(select(price_history.c.previous_price)) == 8010
        line = connection.execute(select(sale_items)).mappings().one()
        assert (line["unit_price"], line["unit_cost"], line["total_price"], line["product_name"]) == (8010, 4501, 16017, "Mouse")
        indicators = analytics.overview(connection, {})
        assert indicators["metrics"]["faturamento_total"] == 160.17
        assert indicators["metrics"]["lucro_bruto"] == 70.15
        assert indicators["sales"][0]["origem"] == "Manual"
        with pytest.raises(service.Conflict):
            service.record_sale(connection, sale_payload(seller, product, "first", 1))


def test_sku_and_fk_constraints(growth_db):
    with growth_db.begin() as connection:
        _, product_id = create_fixture(connection)
        product = service.get(connection, products, product_id)
        with pytest.raises(IntegrityError), connection.begin_nested():
            service.create_product(connection, {"sku": "ms-1", "name": "Outro",
                "category_id": product["category_id"], "sale_price": "15.5", "cost_price": "1.3"})
        with pytest.raises(IntegrityError), connection.begin_nested():
            service.put(connection, inventory, product_id=9999, quantity=0, minimum_stock=0)
        with pytest.raises(ValueError):
            service.cents("0.019")


def test_concurrency_rolls_back_entire_sale(growth_db):
    with growth_db.begin() as connection:
        seller, product = create_fixture(connection, stock=1)
    barrier = Barrier(2)

    def attempt(reference):
        barrier.wait(timeout=5)
        try:
            with growth_db.begin() as connection:
                lock_writes(connection)
                service.record_sale(connection, sale_payload(seller, product, reference))
            return True
        except service.Conflict:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, ["a", "b"])) == [False, True]
    with growth_db.connect() as connection:
        assert connection.scalar(select(inventory.c.quantity)) == 0
        assert connection.scalar(select(func.count()).select_from(sales)) == 1
        assert connection.scalar(select(func.count()).select_from(sale_items)) == 1


def test_multi_item_sale_is_atomic_when_last_item_fails(growth_db):
    with growth_db.begin() as connection:
        seller, product = create_fixture(connection)
    payload = sale_payload(seller, product, "partial")
    payload["items"].append({"product_id": 987, "quantity": 1})
    with pytest.raises(service.Missing), growth_db.begin() as connection:
        lock_writes(connection)
        service.record_sale(connection, payload)
    with growth_db.connect() as connection:
        assert connection.scalar(select(inventory.c.quantity)) == 2
        assert connection.scalar(select(func.count()).select_from(sales)) == 0


def test_historical_reconciliation_duplicates_and_restore(growth_db, tmp_path):
    source = ROOT / "data" / "raw" / "vendas.csv"
    content = source.read_bytes()
    with growth_db.begin() as connection:
        lock_writes(connection)
        report = migrate(connection, source.name, content, "origem-demo", tmp_path / "csv")
        assert report["before"] == report["after"] == [50, 14_762_500, 11_093_400, 188]
        assert migrate(connection, source.name, content, "origem-demo", tmp_path / "csv")["reused"]
        assert migrate(connection, source.name, content, "outra-origem", tmp_path / "csv")["reused"]
        assert not connection.scalar(select(func.sum(inventory.c.quantity)))
        assert all(value is None for value in connection.scalars(select(products.c.sale_price)))
        assert len(list(connection.scalars(select(inventory_movements.c.id)))) == 0
    assert source.read_bytes() == content
    assert next((tmp_path / "csv").glob("*.csv")).read_bytes() == content
    if growth_db.dialect.name != "sqlite":
        return
    dump = backup(tmp_path / "restore", growth_db.url)
    restored = connect("sqlite:///" + dump.as_posix())
    try:
        with restored.connect() as connection:
            assert analytics.overview(connection, {})["count"] == 50
    finally:
        restored.dispose()


def test_fixture_has_quarantined_rows(growth_db, tmp_path):
    file = ROOT / "data" / "raw" / "vendas_teste.csv"
    with growth_db.begin() as connection:
        lock_writes(connection)
        result = migrate(connection, file.name, file.read_bytes(), "qualidade", tmp_path)
        assert result["issues"]
        assert result["imported"] + result["rejected"] + result["duplicatesRemoved"] == result["received"]


def test_scheduler_pause_concurrent_tick_and_limit(growth_db):
    now = simulation.utcnow()
    with growth_db.begin() as connection:
        assert simulation.tick(connection, now) is None
        simulation.configure(connection, {"enabled": True, "interval_minutes": 1, "max_total_products": 1,
                                          "min_new_products": 1, "max_new_products": 1, "min_new_sales": 1,
                                          "max_new_sales": 2, "max_records_per_run": 3}, now - timedelta(minutes=1))
    barrier = Barrier(2)

    def execute(_):
        barrier.wait(timeout=5)
        with growth_db.begin() as connection:
            return simulation.tick(connection, now)

    with ThreadPoolExecutor(max_workers=2) as pool:
        executed = [item for item in pool.map(execute, range(2)) if item]
    assert len(executed) == 1
    assert executed[0]["execution_status"] == "success"
    assert executed[0]["generated_products"] == 1
    assert 1 <= executed[0]["generated_sales"] <= 2
    with growth_db.begin() as connection:
        lock_writes(connection)
        simulation.configure(connection, {"enabled": False}, now)
        assert simulation.tick(connection, now + timedelta(minutes=5)) is None
        result = analytics.overview(connection, {"source": "simulation"})
        assert all(row["origem"] == "Simulação" for row in result["sales"])


def test_failed_batch_rolls_back_and_can_resume(growth_db, monkeypatch):
    original = simulation.run_batch

    def fail(connection, *arguments):
        service.named(connection, categories, {"name": "Rollback"})
        raise RuntimeError("sensitive db message")

    monkeypatch.setattr(simulation, "run_batch", fail)
    with growth_db.begin() as connection:
        lock_writes(connection)
        bad = simulation.run(connection, "manual:retry")
        assert bad["execution_status"] == "failed"
        assert "sensitive" not in bad["error_message"]
        assert connection.scalar(select(func.count()).select_from(categories)) == 0
        assert simulation.run(connection, "manual:retry")["execution_status"] == "failed"
    monkeypatch.setattr(simulation, "run_batch", original)
    with growth_db.begin() as connection:
        lock_writes(connection)
        assert simulation.run(connection, "manual:recovery", rng=Random(7))["execution_status"] == "success"
        assert connection.scalar(select(func.count()).select_from(generation_logs)) == 2


def test_management_endpoints_auth_and_live_contract(growth_db, monkeypatch):
    monkeypatch.setenv("DATAVISION_ADMIN_TOKEN", TOKEN)
    headers = {"Authorization": "Bearer " + TOKEN}
    async def verify():
        transport = httpx.ASGITransport(app=web.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
            assert (await client.get("/api/products")).status_code == 401
            denied = await client.post("/api/simulation/start", json={}, headers={"Authorization": "Bearer wrong"})
            assert denied.status_code == 401
            category = await client.post("/api/categories", headers=headers, json={"name": "Acessórios"})
            assert category.status_code == 201
            duplicate = await client.post("/api/categories", headers=headers, json={"name": "acessórios"})
            assert duplicate.status_code == 409
            assert (await client.post("/api/products", headers=headers, json=[])).status_code == 400
            assert (await client.get("/api/products?limit=200", headers=headers)).status_code == 400
            assert (await client.get("/api/products/2147483648", headers=headers)).status_code == 400
            assert (await client.get("/api/products/1000001", headers=headers)).status_code == 404
            for base, expected_count in (("demo", 50), ("growth", 0)):
                url = f"/api/bases/{base}/analise"
                assert (await client.get(url)).json()["count"] == expected_count
                for invalid_range in ({"start": "2026-02-30"}, {"start": "2026-02-02", "end": "2026-02-01"}):
                    assert (await client.get(url, params=invalid_range)).status_code == 400
            metadata = (await client.get("/api/bases/growth")).json()
            unchanged = await client.get("/api/bases/growth", params={"revision": metadata["revision"]})
            assert unchanged.json()["unchanged"]
            for _ in range(2):
                run = await client.post("/api/simulation/run", json={"reference": "a"}, headers=headers)
                assert run.status_code == 200
            state = (await client.get("/api/simulation/status", headers=headers)).json()
            assert (await client.get("/api/bases/growth")).json()["revision"] > metadata["revision"]
            assert not state["settings"]["enabled"]
            assert state["generatedSales"] >= 1
            assert state["counts"]["generation_logs"] == 1
            assert (await client.get("/api/bases/growth/export/xlsx")).content.startswith(b"PK")

    asyncio.run(verify())


def test_period_comparison_respects_scenario_and_payment_filters(growth_db):
    with growth_db.begin() as connection:
        seller, product = create_fixture(connection, stock=4)
        for when, qty, payment in [("2026-01-10", 1, "Pix"), ("2026-01-11", 2, "Pix"), ("2026-01-11", 1, "Cartão")]:
            purchase = {**sale_payload(seller, product, when + payment, qty),
                        "sale_date": when, "payment_method": payment}
            service.record_sale(connection, purchase, source="simulation", scenario="promocoes")
        query = {"start": "2026-01-11", "end": "2026-01-11", "compare": "previous",
                 "scenario": "promocoes", "payment": "Pix"}
        result = analytics.overview(connection, query)
        assert result["count"] == 1
        assert result["comparison"]["start"] == "2026-01-10"
        assert result["comparison"]["metrics"]["units"] == {"previous": 1.0, "growthPct": 100.0}
        assert analytics.describe(connection)["extraFilters"]["scenario"] == ["promocoes"]
        empty = analytics.overview(connection, {**query, "payment": "Cartão"})
        assert empty["comparison"]["metrics"]["revenue"]["growthPct"] is None
