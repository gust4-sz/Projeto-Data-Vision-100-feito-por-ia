"""Indicadores com agregação SQL e linhas do painel paginadas."""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from time import monotonic

from sqlalchemy import String, cast, distinct, func, select

from src.periods import comparison, date_bounds, previous_period
from .schema import categories, generation_logs, inventory, products, sale_items, sales, sellers
from .service import MAX_SALES, integer
from .simulation import DEFAULTS, get_settings, utcnow

DIMENSIONS = {"produto": sale_items.c.product_name, "categoria": sale_items.c.category_name,
              "vendedor": sale_items.c.seller_name}
JOIN = sale_items.join(sales, sales.c.id == sale_items.c.sale_id)
COST = sale_items.c.unit_cost * sale_items.c.quantity
EXTRA_FILTERS = {"scenario": sales.c.scenario, "payment": sales.c.payment_method}


def conditions(query):
    where = []
    for key, field in {**DIMENSIONS, **EXTRA_FILTERS}.items():
        if query.get(key):
            if len(query[key]) > 200:
                raise ValueError("O valor de filtro é muito longo.")
            where.append(field == query[key])
    start, end = date_bounds(query)
    if start:
        where.append(sales.c.sale_date >= start)
    if end:
        where.append(sales.c.sale_date <= end)
    if query.get("source"):
        if query["source"] not in {"manual", "simulation", "historical"}:
            raise ValueError("Origem de venda desconhecida.")
        where.append(sales.c.source == query["source"])
    return where


def amount(cents):
    return None if cents is None else float(Decimal(cents) / 100)


def totals():
    return (
        func.count(distinct(sales.c.id)).label("count"),
        func.count().label("lines"),
        func.coalesce(func.sum(sale_items.c.quantity), 0).label("quantity"),
        func.coalesce(func.sum(sale_items.c.total_price), 0).label("revenue"),
        func.sum(COST).label("cost"),
        func.count(sale_items.c.unit_cost).label("known_cost"),
    )


def summarized(row):
    cost = row.cost if row.known_cost == row.lines else None
    return {"faturamento": amount(row.revenue), "custo_total": amount(cost),
            "lucro_bruto": amount(row.revenue - cost) if cost is not None else None,
            "unidades_vendidas": row.quantity, "quantidade_vendas": row.count}


def summary(connection, where):
    return connection.execute(select(*totals()).select_from(JOIN).where(*where)).one()


def group(connection, name, field, where, limit=10, reverse=False):
    aggregated = select(field.label("name"), *totals()).select_from(JOIN).where(*where).group_by(field).subquery()
    if name == "mes":
        order = aggregated.c.name.asc()
    elif name == "produto":
        order = aggregated.c.quantity.asc() if reverse else aggregated.c.quantity.desc()
    elif name == "categoria":
        order = (aggregated.c.revenue - aggregated.c.cost).desc().nulls_last() if reverse else aggregated.c.revenue.desc()
    else:
        order = aggregated.c.revenue.desc()
    rows = connection.execute(select(aggregated).order_by(order, aggregated.c.name).limit(limit))
    return [{name: row.name, **summarized(row)} for row in rows]


def lines(connection, where, limit, offset=0):
    query = select(sales.c.reference, sales.c.sale_date, sales.c.source, sales.c.scenario,
                   sale_items.c.product_name, sale_items.c.category_name, sale_items.c.seller_name,
                   sale_items.c.quantity, sale_items.c.unit_price, sale_items.c.unit_cost, sale_items.c.discount,
                   sale_items.c.total_price).select_from(JOIN).where(*where).order_by(
        sales.c.sale_date.desc(), sales.c.id.desc(), sale_items.c.id).limit(limit).offset(offset)
    for row in connection.execute(query):
        cost = row.unit_cost * row.quantity if row.unit_cost is not None else None
        yield {"id_venda": row.reference, "data": row.sale_date.isoformat(), "produto": row.product_name,
               "categoria": row.category_name, "vendedor": row.seller_name, "quantidade": row.quantity,
               "preco_unitario": amount(row.unit_price), "custo_unitario": amount(row.unit_cost),
               "desconto": amount(row.discount), "faturamento": amount(row.total_price),
               "custo_total": amount(cost), "lucro_bruto": amount(row.total_price - cost) if cost is not None else None,
               "origem": {"manual": "Manual", "historical": "Histórico", "simulation": "Simulação"}[row.source],
               "cenario": row.scenario}


def describe(connection):
    start, end, received = connection.execute(select(func.min(sales.c.sale_date), func.max(sales.c.sale_date),
                                                      func.count()).select_from(sales)).one()
    fields = {key: list(connection.scalars(select(field).distinct().order_by(field))) for key, field in DIMENSIONS.items()}
    extra = {key: list(connection.scalars(select(field).where(field.is_not(None)).distinct().order_by(field)))
             for key, field in EXTRA_FILTERS.items()}
    return {"start": start.isoformat() if start else "", "end": end.isoformat() if end else "",
            "filters": fields, "extraFilters": extra, "sourceRows": received, "validRows": received, "issues": 0, "costs": True, "units": True}


def overview(connection, query):
    initial = monotonic()
    where = conditions(query)
    period = previous_period(query)
    row = summary(connection, where)
    per_page = 25
    page = min(integer(int(query.get("page", "1")), "Página", 1, 1_000_000),
               max(1, (row.lines + per_page - 1) // per_page))
    complete = row.known_cost == row.lines and row.lines > 0
    cost = row.cost if complete else None
    metrics = {
        "faturamento_total": amount(row.revenue), "custo_total": amount(cost),
        "lucro_bruto": amount(row.revenue - cost) if cost is not None else None,
        "margem_lucro_pct": float(Decimal(row.revenue - cost) * 100 / row.revenue) if complete and row.revenue else None,
        "ticket_medio": amount(Decimal(row.revenue) / row.count) if row.count else None,
        "unidades_vendidas": row.quantity,
    }
    month = func.substr(cast(sales.c.sale_date, String), 1, 7)
    groups = {
        "mensal": group(connection, "mes", month, where, 1200),
        "categorias": group(connection, "categoria", DIMENSIONS["categoria"], where, reverse=complete),
        "produtos": group(connection, "produto", DIMENSIONS["produto"], where),
        "produtosMenosVendidos": group(connection, "produto", DIMENSIONS["produto"], where, reverse=True),
        "vendedores": group(connection, "vendedor", DIMENSIONS["vendedor"], where),
    }
    stock, critical = connection.execute(select(func.coalesce(func.sum(inventory.c.quantity), 0),
                                                func.count().filter(inventory.c.quantity <= inventory.c.minimum_stock))
        .select_from(inventory.join(products)).where(products.c.active.is_(True))).one()
    catalog = connection.scalar(select(func.count()).select_from(products))
    start_today = datetime.combine(utcnow().date(), time.min, tzinfo=timezone.utc)
    added = connection.scalar(select(func.count()).select_from(sales).where(sales.c.created_at >= start_today))
    now = utcnow().isoformat()
    result = {"page": page, "count": row.count, "rowCount": row.lines,
            "sales": list(lines(connection, where, per_page, (page - 1) * per_page)),
            "metrics": metrics, "groups": groups, "costs": complete, "updatedAt": now,
            "growth": {"stock": stock, "critical": critical, "products": catalog, "salesToday": added,
                       "queryMs": round((monotonic() - initial) * 1000, 1)}}
    if period:
        previous = summary(connection, conditions({**query, "start": period[0].isoformat(), "end": period[1].isoformat()}))
        result["comparison"] = comparison(period,
            {"revenue": amount(row.revenue), "sales": row.count, "units": row.quantity},
            {"revenue": amount(previous.revenue), "sales": previous.count, "units": previous.quantity})
    return result


def health(connection):
    stamp = utcnow()
    row = get_settings(connection)
    settings = {**DEFAULTS, **row["settings"]}
    heartbeat = row["heartbeat"]
    if heartbeat and heartbeat.tzinfo is None:
        heartbeat = heartbeat.replace(tzinfo=timezone.utc)
    logs = select(generation_logs).order_by(generation_logs.c.id.desc())
    recent = connection.execute(logs.limit(3)).mappings().all()
    last_auto = connection.execute(logs.where(generation_logs.c.scheduled.is_(True)).limit(1)).mappings().first()
    critical = connection.scalar(select(func.count()).select_from(inventory.join(products))
                                 .where(inventory.c.quantity <= inventory.c.minimum_stock, products.c.active.is_(True)))
    counts = {table.name: connection.scalar(select(func.count()).select_from(table))
              for table in (products, sales, sale_items, categories, sellers, inventory, generation_logs)}
    failures, generated, average = connection.execute(select(
        func.count().filter(generation_logs.c.execution_status == "failed"),
        func.coalesce(func.sum(generation_logs.c.generated_sales), 0),
        func.avg(generation_logs.c.execution_duration))).one()
    timestamp = func.timezone("UTC", sales.c.created_at) if connection.dialect.name == "postgresql" else sales.c.created_at
    day = func.substr(cast(timestamp, String), 1, 10).label("day")
    since = stamp - timedelta(days=30)
    daily = connection.execute(select(day, func.count().label("sales")).where(sales.c.created_at >= since)
                               .group_by(day).order_by(day.desc()))
    if connection.dialect.name == "postgresql":
        size = connection.scalar(select(func.pg_database_size(func.current_database())))
    else:
        size = connection.exec_driver_sql("PRAGMA page_count").scalar() * connection.exec_driver_sql("PRAGMA page_size").scalar()
    return {
        "settings": settings, "heartbeat": heartbeat, "nextRun": row["next_run"],
        "schedulerOnline": bool(heartbeat and (stamp - heartbeat).total_seconds() < 60),
        "lastAutomaticRun": last_auto["execution_date"] if last_auto else None,
        "databaseBytes": size, "counts": counts, "failures": failures, "generatedSales": generated,
        "dailyGrowth": [{"date": row.day, "sales": row.sales} for row in daily],
        "averageGenerationSeconds": float(average) if average is not None else None,
        "alerts": [message for condition, message in (
            (critical > 0, f"{critical} produtos com estoque crítico."),
            (counts["products"] >= .9 * settings["max_total_products"], "O catálogo está próximo do limite."),
            (counts["sales"] >= .9 * MAX_SALES, "A base está próxima do limite de vendas."),
            (len(recent) == 3 and all(log["execution_status"] == "failed" for log in recent), "Três lotes consecutivos falharam."),
            (settings["enabled"] and (not heartbeat or (stamp - heartbeat).total_seconds() >= 60), "Agendador sem sinal recente."),
        ) if condition],
    }
