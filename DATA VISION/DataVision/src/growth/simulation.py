"""DataVision Growth Engine. Um lote e seu resultado são confirmados juntos."""
import calendar
import logging
import random
from datetime import datetime, timedelta, timezone
from time import monotonic, sleep
from uuid import uuid4

from sqlalchemy import func, select, update

from .connection import engine, lock_writes
from .event_log import event
from .schema import categories, category_key, customers, generation_logs, inventory, products, sales, sellers, simulation
from .service import BUSINESS_ZONE, MAX_QUANTITY, MAX_SALES, boolean, create_product, decimal_string, edit_product, integer, move_stock, put, record_sale

CATALOG = (
    ("Informática", "Notebook", ("14 pol.", "15 pol.", "16 pol."), 1600, 4900),
    ("Hardware", "Placa-mãe", ("Mini-ITX", "Micro-ATX", "ATX"), 360, 1100),
    ("Periféricos", "Teclado", ("Compacto", "Mecânico", "Sem fio"), 55, 280),
    ("Smartphones", "Smartphone", ("128 GB", "256 GB", "512 GB"), 650, 2300),
    ("Eletrônicos", "Monitor", ("24 pol.", "27 pol.", "32 pol."), 420, 1500),
    ("Acessórios", "Hub USB", ("4 portas", "7 portas", "USB-C"), 38, 220),
    ("Games", "Controle", ("USB", "Bluetooth", "Pro"), 95, 390),
    ("Redes", "Roteador", ("Wi-Fi 6", "Wi-Fi 6E", "Wi-Fi 7"), 160, 760),
    ("Armazenamento", "SSD", ("512 GB", "1 TB", "2 TB"), 125, 640),
    ("Equipamentos corporativos", "Nobreak", ("600 VA", "1200 VA", "2200 VA"), 350, 1200),
)
BRANDS = ("Lúmina Labs", "Pulsar Norte", "Orbe Circuitos", "Vértice Digital")
SCENARIOS = {
    "normal": (1, 1, 0), "alta_demanda": (1.5, 1, 0), "black_friday": (2, 1, 15),
    "natal": (1.6, 1, 8), "queda": (.5, .7, 0), "lancamento": (1.2, 1.5, 4),
    "escassez": (.65, .2, 0), "promocoes": (1.35, 1, 10), "expansao": (1, 2, 0),
}
DEFAULTS = {
    "enabled": False, "interval_minutes": 60, "min_new_products": 0, "max_new_products": 2,
    "min_new_sales": 5, "max_new_sales": 20, "max_total_products": 10000,
    "max_records_per_run": 100, "stock_replenishment_probability": .20,
    "price_update_probability": .05, "scenario": "normal", "demand_multiplier": 1.0,
    "supply_multiplier": 1.0, "promotion_discount_percent": None,
}
REGIONS = ("Sudeste", "Sul", "Nordeste", "Norte", "Centro-Oeste")


def utcnow():
    return datetime.now(timezone.utc)


def get_settings(connection):
    return connection.execute(select(simulation).where(simulation.c.id == 1)).mappings().one()


def configure(connection, changes, now=None):
    now = now or utcnow()
    current = get_settings(connection)
    if changes.keys() - DEFAULTS.keys():
        raise ValueError("Configuração de simulação desconhecida.")
    settings = {**DEFAULTS, **current["settings"], **changes}
    boolean(settings["enabled"], "Simulação ativa")
    for key, low, high in (
        ("interval_minutes", 1, 10080), ("min_new_products", 0, 1000), ("max_new_products", 0, 1000),
        ("min_new_sales", 0, 1000), ("max_new_sales", 0, 1000),
        ("max_total_products", 1, 100000), ("max_records_per_run", 1, 1000),
    ):
        integer(settings[key], key, low, high)
    for key, high in (("stock_replenishment_probability", 1), ("price_update_probability", 1),
                      ("demand_multiplier", 4), ("supply_multiplier", 4)):
        value = settings[key]
        if type(value) not in (int, float) or not 0 <= value <= high:
            raise ValueError(f"Informe {key} entre 0 e {high}.")
    if not isinstance(settings["scenario"], str) or settings["scenario"] not in SCENARIOS:
        raise ValueError("Cenário desconhecido.")
    if settings["promotion_discount_percent"] is not None:
        integer(settings["promotion_discount_percent"], "Desconto promocional", 0, 50)
    if settings["min_new_products"] > settings["max_new_products"] or settings["min_new_sales"] > settings["max_new_sales"]:
        raise ValueError("O mínimo não pode superar o máximo.")
    if settings["min_new_products"] + settings["min_new_sales"] > settings["max_records_per_run"]:
        raise ValueError("O limite do lote deve comportar os mínimos de produtos e vendas.")
    previous = {**DEFAULTS, **current["settings"]}
    next_run = current["next_run"]
    if not settings["enabled"]:
        next_run = None
    elif next_run is None or previous["interval_minutes"] != settings["interval_minutes"]:
        next_run = now + timedelta(minutes=settings["interval_minutes"])
    connection.execute(update(simulation).where(simulation.c.id == 1)
                       .values(settings=settings, next_run=next_run))
    return settings


def lookup(connection, table, key, value, **fields):
    if table is categories:
        existing = connection.scalar(select(table.c.id).where(table.c.name_key == category_key(value)))
    else:
        existing = connection.scalar(select(table.c.id).where(table.c[key] == value))
    return existing if existing is not None else put(connection, table, **{key: value}, **fields)


def create_catalog_product(connection, rng):
    name, kind, variants, low, high = rng.choice(CATALOG)
    sku_fragment = uuid4().hex[:12].upper()
    category_id = lookup(connection, categories, "name", name)
    brand = rng.choice(BRANDS)
    variant = rng.choice(variants)
    index = variants.index(variant)
    cost = rng.randint(low + (high - low) * index // 4, high)
    price_cents = cost * rng.randint(122, 165)
    return create_product(connection, {
        "sku": f"SIM-{sku_fragment}", "name": f"{kind} {brand} {variant} DV-{sku_fragment}",
        "brand": brand, "description": f"{kind} da linha fictícia {brand}, versão {variant}.",
        "category_id": category_id, "cost_price": cost, "sale_price": decimal_string(price_cents),
        "quantity": rng.randint(20, 90), "minimum_stock": 8,
    }, simulated=True)


def simulation_participants(connection):
    salespeople = [
        lookup(connection, sellers, "code", f"SIM-{index}", name=f"Vendedor simulado {index}", department="Simulação")
        for index in range(1, 6)
    ]
    clients = [
        lookup(connection, customers, "code", f"SIM-{index}", name=f"Cliente fictício {index:02d}",
               region=region, simulated=True)
        for index, region in enumerate(REGIONS, start=1)
    ]
    return salespeople, clients


def run_batch(connection, settings, key, now, catalog_rng):
    local_date = now.astimezone(BUSINESS_ZONE).date()
    demand, supply, discount = SCENARIOS[settings["scenario"]]
    supply *= settings["supply_multiplier"]
    if settings["promotion_discount_percent"] is not None:
        discount = settings["promotion_discount_percent"]
    quantity_in_catalog = connection.scalar(select(func.count()).select_from(products))
    sale_count = connection.scalar(select(func.count()).select_from(sales))
    limit = settings["max_records_per_run"]
    available_sales = max(0, MAX_SALES - sale_count)
    catalog_space = max(0, settings["max_total_products"] - quantity_in_catalog)
    new_product_target = catalog_rng.randint(settings["min_new_products"], settings["max_new_products"])
    if settings["scenario"] in ("lancamento", "expansao"):
        new_product_target = max(new_product_target, settings["max_new_products"] - 1)
    generated = min(catalog_space, new_product_target, limit - settings["min_new_sales"])
    for _ in range(generated):
        create_catalog_product(connection, catalog_rng)
    active_simulated = connection.scalar(select(products.c.id).where(
        products.c.active.is_(True), products.c.simulated.is_(True)).limit(1))
    if active_simulated is None and not generated and catalog_space and settings["max_new_products"] and limit:
        create_catalog_product(connection, catalog_rng)
        generated = 1

    inventory_rows = connection.execute(select(
        products.c.id, products.c.sale_price, inventory.c.quantity, inventory.c.minimum_stock,
    ).join(inventory, inventory.c.product_id == products.c.id)
      .where(products.c.active.is_(True), products.c.simulated.is_(True), products.c.sale_price.is_not(None))
      .order_by(products.c.id)).mappings().all()
    if not inventory_rows:
        return generated, 0
    salespeople, clients = simulation_participants(connection)
    weekday = .7 if local_date.weekday() >= 5 else 1.05
    season = 1.15 if local_date.month in (11, 12) else 1
    if local_date.month == 11 and local_date.weekday() == calendar.FRIDAY and local_date.day >= 23:
        season *= 1.2
    momentum = 1 + min(quantity_in_catalog / 5000, .25)
    requested = catalog_rng.randint(settings["min_new_sales"], settings["max_new_sales"])
    adjusted = round(requested * demand * settings["demand_multiplier"] * weekday * season * momentum)
    target = min(settings["max_new_sales"], max(settings["min_new_sales"], adjusted), limit - generated, available_sales)
    entries = {row.id: dict(row) for row in inventory_rows}
    completed = 0
    for index in range(target):
        in_stock = [entry for entry in entries.values() if entry["quantity"] > 0]
        if not in_stock:
            break
        seller_id = catalog_rng.choices(salespeople, weights=(4, 2, 3, 1, 2))[0]
        region_index = catalog_rng.choices(range(len(clients)), weights=(5, 3, 3, 1, 2))[0]
        weights = [(1 + entry["id"] % 7) * (1.4 if entry["id"] % 5 == region_index else 1)
                   / max(entry["sale_price"] / 10000, 1) ** .45 for entry in in_stock]
        entry = catalog_rng.choices(in_stock, weights=weights)[0]
        quantity = min(entry["quantity"], catalog_rng.choices((1, 2, 3), weights=(8, 2, 1))[0])
        record_sale(connection, {
            "reference": f"{key}:{index}", "seller_id": seller_id, "customer_id": clients[region_index],
            "sale_date": local_date.isoformat(),
            "payment_method": catalog_rng.choices(("Pix", "Cartão", "Boleto"), weights=(5, 4, 1))[0],
            "items": [{"product_id": entry["id"], "quantity": quantity,
                       "discount": decimal_string(quantity * entry["sale_price"] * discount // 100)}],
        }, source="simulation", scenario=settings["scenario"])
        entry["quantity"] -= quantity
        completed += 1

    budget = limit - generated - completed
    for entry in entries.values():
        if not budget:
            break
        if entry["quantity"] <= entry["minimum_stock"] and catalog_rng.random() < settings["stock_replenishment_probability"] * supply:
            added = min(MAX_QUANTITY - entry["quantity"], max(1, round(catalog_rng.randint(20, 65) * supply)))
            if added:
                move_stock(connection, entry["id"], added, "replenishment")
                budget -= 1
        if budget and catalog_rng.random() < settings["price_update_probability"]:
            price = min(100_000_000, entry["sale_price"] * catalog_rng.randint(95, 108) // 100)
            if price != entry["sale_price"]:
                edit_product(connection, entry["id"], {"sale_price": decimal_string(price)})
                budget -= 1
    return generated, completed


def run(connection, key, scheduled=False, now=None, rng=None):
    now = now or utcnow()
    existing = connection.execute(select(generation_logs).where(generation_logs.c.run_key == key)).mappings().first()
    if existing:
        return dict(existing)
    settings = {**DEFAULTS, **get_settings(connection)["settings"]}
    started = monotonic()
    generated = completed = 0
    status = "success"
    error = None
    try:
        with connection.begin_nested():
            generated, completed = run_batch(connection, settings, key, now, rng or random.Random())
    except Exception as failure:
        event(logging.WARNING, "simulation_rollback", error_type=type(failure).__name__)
        status = "failed"
        error = str(failure) if isinstance(failure, ValueError) else "Falha interna. Nenhuma alteração do lote foi aplicada."
    values = dict(run_key=key, execution_date=now, scheduled=scheduled, scenario=settings["scenario"],
                  generated_products=generated, generated_sales=completed, execution_status=status,
                  execution_duration=round(monotonic() - started, 3), error_message=error)
    put(connection, generation_logs, **values)
    event(logging.INFO, "simulation_attempt", status=status, scheduled=scheduled,
          products=generated, sales=completed, duration_seconds=values["execution_duration"])
    return values


def tick(connection, now=None):
    now = now or utcnow()
    lock_writes(connection, changed=False)
    current = get_settings(connection)
    next_run = current["next_run"]
    if next_run and next_run.tzinfo is None:
        next_run = next_run.replace(tzinfo=timezone.utc)
    connection.execute(update(simulation).where(simulation.c.id == 1).values(heartbeat=now))
    settings = {**DEFAULTS, **current["settings"]}
    if not settings["enabled"] or next_run is None or next_run > now:
        return None
    result = run(connection, f"scheduled:{next_run.isoformat()}", scheduled=True, now=now)
    # Processa apenas um lote após indisponibilidade, sem recuperar toda a fila.
    connection.execute(update(simulation).where(simulation.c.id == 1)
                       .values(next_run=now + timedelta(minutes=settings["interval_minutes"]),
                               revision=simulation.c.revision + 1))
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    while True:
        try:
            with engine().begin() as db:
                tick(db)
        except Exception as failure:
            event(logging.WARNING, "scheduler_unavailable", error_type=type(failure).__name__)
        sleep(15)
