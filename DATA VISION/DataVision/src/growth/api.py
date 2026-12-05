"""API REST para gestão, simulação e consulta da base operacional."""
import csv
import hmac
import io
import json
import logging
import os
from collections import deque
from functools import wraps
from threading import Lock
from time import monotonic
from uuid import uuid4

from openpyxl import Workbook
from sqlalchemy import asc, desc, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from security.file_security import LIMITE_UPLOAD_BYTES
from src.export_safety import _proteger_texto
from . import analytics, service, simulation
from .connection import backup_dir, engine, lock_writes
from .event_log import event
from .migration import migrate
from .schema import categories, category_key, customers, generation_logs, imports, inventory, inventory_movements, price_history, products, sale_items, sales, sellers, simulation as schedule

TRAFFIC = deque()
QUERY_DURATIONS = deque(maxlen=100)
TRAFFIC_LOCK = Lock()
TABLES = {"products": products, "categories": categories, "sellers": sellers, "customers": customers,
          "sales": sales, "inventory": inventory, "inventory/movements": inventory_movements,
          "price-history": price_history, "simulation/logs": generation_logs, "historical/imports": imports}


def require_admin(request):
    secret = os.getenv("DATAVISION_ADMIN_TOKEN", "")
    header = request.headers.get("authorization", "")
    if len(secret) < 32:
        raise HTTPException(503, "Configure o token administrativo no servidor.")
    if not hmac.compare_digest(header.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401, "Autenticação administrativa necessária.")
    now = monotonic()
    with TRAFFIC_LOCK:
        while TRAFFIC and TRAFFIC[0] < now - 60:
            TRAFFIC.popleft()
        if len(TRAFFIC) >= 120:
            raise HTTPException(429, "Limite administrativo atingido. Tente novamente em um minuto.")
        TRAFFIC.append(now)


async def body(request, limit):
    if int(request.headers.get("content-length", "0")) > limit:
        raise HTTPException(413, "O conteúdo excede o limite permitido.")
    result = bytearray()
    async for chunk in request.stream():
        if len(result) + len(chunk) > limit:
            raise HTTPException(413, "O conteúdo excede o limite permitido.")
        result.extend(chunk)
    return result


def error_response(error):
    if isinstance(error, HTTPException):
        return JSONResponse({"error": error.detail}, status_code=error.status_code)
    if isinstance(error, service.Missing):
        return JSONResponse({"error": str(error)}, status_code=404)
    if isinstance(error, (service.Conflict, IntegrityError)):
        return JSONResponse({"error": str(error) if isinstance(error, service.Conflict)
                             else "Operação conflita com um registro ou vínculo existente."}, status_code=409)
    if isinstance(error, (ValueError, OverflowError)):
        return JSONResponse({"error": str(error)}, status_code=400)
    event(logging.WARNING, "operation_failed", error_type=type(error).__name__)
    return JSONResponse({"error": "Base operacional indisponível. Confira a conexão e as migrações."}, status_code=503)


def dispatch(action, request, payload, write):
    with engine().connect() as connection:
        if not write and connection.dialect.name == "postgresql":
            connection.execution_options(isolation_level="REPEATABLE READ")
        with connection.begin():
            if write:
                lock_writes(connection)
            elif connection.dialect.name == "sqlite":
                connection.exec_driver_sql("BEGIN")
            return action(connection, request, payload)


def route(action, admin=True, write=False, upload=False):
    @wraps(action)
    async def endpoint(request):
        started = monotonic()
        try:
            if admin:
                require_admin(request)
            payload = {}
            if upload:
                if request.headers.get("content-type") != "application/octet-stream":
                    raise HTTPException(415, "Envie o CSV como application/octet-stream.")
                payload = bytes(await body(request, LIMITE_UPLOAD_BYTES))
            elif write:
                if request.headers.get("content-type", "").split(";")[0] != "application/json":
                    raise HTTPException(415, "Envie um objeto JSON.")
                payload = json.loads(await body(request, 65536))
                if not isinstance(payload, dict):
                    raise ValueError("Envie um objeto JSON.")
            response = await run_in_threadpool(dispatch, action, request, payload, write)
        except (ValueError, OverflowError, SQLAlchemyError, HTTPException, RuntimeError, OSError) as error:
            response = error_response(error)
        if write or response.status_code >= 400 or action is overview:
            event(logging.WARNING if response.status_code >= 400 else logging.INFO, "http_operation",
                  operation=action.__name__, method=request.method, status=response.status_code,
                  duration_ms=round((monotonic() - started) * 1000, 1))
        return response
    return endpoint


def collection(table):
    def read(connection, request, _payload):
        query = request.query_params
        page = service.integer(int(query.get("page", "1")), "Página", 1, 100_000)
        limit = service.integer(int(query.get("limit", "25")), "Limite", 1, 100)
        allowed_sort = {"id", "name", "sku", "quantity", "sale_date", "execution_date"}
        sort = query.get("sort", "id")
        direction = query.get("order", "desc")
        if sort not in allowed_sort or sort not in table.c or direction not in ("asc", "desc"):
            raise ValueError("Ordenação inválida.")
        where = []
        if query.get("search"):
            value = service.text(query["search"], "Busca", 120)
            if "name" not in table.c:
                raise ValueError("Busca por nome indisponível neste recurso.")
            where.append(table.c.name.icontains(value, autoescape=True))
        for field in ("category_id", "seller_id", "product_id"):
            if field in query:
                if field not in table.c:
                    raise ValueError("Filtro indisponível neste recurso.")
                where.append(table.c[field] == service.identifier(int(query[field]), field))
        if "active" in query:
            if "active" not in table.c or query["active"] not in ("true", "false"):
                raise ValueError("Filtro de atividade inválido.")
            where.append(table.c.active == (query["active"] == "true"))
        order = asc if direction == "asc" else desc
        columns = [column for column in table.c if column.name not in ("request_hash", "name_key")]
        if table is imports:
            columns.remove(imports.c.summary)
        rows = connection.execute(select(*columns).where(*where).order_by(order(table.c[sort]), order(table.c.id))
                                  .offset((page - 1) * limit).limit(limit)).mappings()
        return JSONResponse({"page": page, "limit": limit, "items": [service.as_json(row) for row in rows],
                             "total": connection.scalar(select(func.count()).select_from(table).where(*where))})
    return route(read)


def create_named(table):
    def handle(connection, _request, payload):
        return JSONResponse({"id": service.named(connection, table, payload)}, status_code=201)
    return route(handle, write=True)


def create_product(connection, _request, payload):
    return JSONResponse({"id": service.create_product(connection, payload)}, status_code=201)


def product_detail(connection, request, _payload):
    return JSONResponse(service.as_json(service.get(connection, products, request.path_params["id"])))


def edit_product(connection, request, payload):
    return JSONResponse({"id": service.edit_product(connection, request.path_params["id"], payload)})


def edit_category(connection, request, payload):
    service.validate_fields(payload, ("name", "description"))
    if not payload:
        raise ValueError("Informe ao menos um campo da categoria.")
    key = request.path_params["id"]
    service.get(connection, categories, key)
    fields = {}
    if "name" in payload:
        fields["name"] = service.text(payload["name"], "Nome")
        fields["name_key"] = category_key(fields["name"])
    if "description" in payload:
        fields["description"] = service.text(payload["description"], "Descrição", 2000, optional=True)
    if fields:
        connection.execute(categories.update().where(categories.c.id == key).values(**fields))
    return JSONResponse({"id": key})


def record_sale(connection, _request, payload):
    return JSONResponse({"id": service.record_sale(connection, payload)}, status_code=201)


def sale_detail(connection, request, _payload):
    key = request.path_params["id"]
    sale = service.as_json(service.get(connection, sales, key))
    sale.pop("request_hash", None)
    rows = connection.execute(select(sale_items).where(sale_items.c.sale_id == key)).mappings()
    return JSONResponse({**sale, "items": [service.as_json(row) for row in rows]})


def replenish(connection, _request, payload):
    service.validate_fields(payload, ("product_id", "quantity"))
    key = service.identifier(payload.get("product_id"), "Produto")
    units = service.integer(payload.get("quantity"), "Quantidade", 1)
    service.get(connection, products, key)
    return JSONResponse({"id": service.move_stock(connection, key, units, "replenishment")}, status_code=201)


def admin_status(connection, _request, _payload):
    values = analytics.health(connection)
    with TRAFFIC_LOCK:
        values["averageQueryMs"] = round(sum(QUERY_DURATIONS) / len(QUERY_DURATIONS), 1) if QUERY_DURATIONS else None
    return JSONResponse(service.as_json(values))


def settings(connection, _request, payload):
    return JSONResponse(simulation.configure(connection, payload))


def toggle(enabled):
    def handle(connection, request, payload):
        return settings(connection, request, {"enabled": enabled})
    return route(handle, write=True)


def run(connection, _request, payload):
    key = service.text(payload.get("reference", uuid4().hex), "Referência do lote", 70)
    result = simulation.run(connection, f"manual:{key}")
    return JSONResponse(service.as_json(result), status_code=409 if result["execution_status"] == "failed" else 200)


def historical(connection, request, payload):
    return JSONResponse(migrate(connection, request.query_params.get("name"), payload,
                                request.query_params.get("namespace"), backup_dir() / "csv"))


def historical_detail(connection, request, _payload):
    return JSONResponse(service.get(connection, imports, request.path_params["id"])["summary"])


def describe(connection, request, _payload):
    revision = connection.scalar(select(schedule.c.revision).where(schedule.c.id == 1))
    if request.query_params.get("revision") == str(revision):
        return JSONResponse({"unchanged": True, "revision": revision})
    return JSONResponse({**analytics.describe(connection), "revision": revision})


def overview(connection, request, _payload):
    result = analytics.overview(connection, request.query_params)
    with TRAFFIC_LOCK:
        QUERY_DURATIONS.append(result["growth"]["queryMs"])
    return JSONResponse(result)


def ranking(dimension):
    def handle(connection, request, _payload):
        limit = service.integer(int(request.query_params.get("limit", "10")), "Limite", 1, 100)
        where = analytics.conditions(request.query_params)
        return JSONResponse(analytics.group(connection, dimension, analytics.DIMENSIONS[dimension], where, limit))
    return route(handle, admin=False)


def export(connection, request, _payload):
    kind = request.path_params["kind"]
    if kind not in ("csv", "xlsx"):
        raise HTTPException(404, "Formato indisponível.")
    where = analytics.conditions(request.query_params)
    data = analytics.summary(connection, where)
    if data.lines > 50000:
        raise HTTPException(413, "Selecione um período com até 50.000 linhas para exportar.")
    fields = ("id_venda", "data", "produto", "categoria", "vendedor", "quantidade", "preco_unitario",
              "custo_unitario", "desconto", "faturamento", "custo_total", "lucro_bruto", "origem", "cenario")
    rows = (tuple(_proteger_texto(row[name]) for name in fields) for row in analytics.lines(connection, where, 50000))
    if kind == "xlsx":
        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet("Vendas")
        sheet.append(fields)
        for row in rows:
            sheet.append(row)
        output = io.BytesIO()
        workbook.save(output)
        content = output.getvalue()
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(fields)
        writer.writerows(rows)
        content = output.getvalue().encode("utf-8-sig")
        media = "text/csv"
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="vendas.{kind}"'})


routes = [
    *[Route(f"/api/{name}", collection(table)) for name, table in TABLES.items()],
    Route("/api/products", route(create_product, write=True), methods=["POST"]),
    Route("/api/products/{id:int}", route(product_detail), methods=["GET"]),
    Route("/api/products/{id:int}", route(edit_product, write=True), methods=["PATCH"]),
    Route("/api/categories", create_named(categories), methods=["POST"]),
    Route("/api/categories/{id:int}", route(edit_category, write=True), methods=["PATCH"]),
    Route("/api/sellers", create_named(sellers), methods=["POST"]),
    Route("/api/sales", route(record_sale, write=True), methods=["POST"]),
    Route("/api/sales/{id:int}", route(sale_detail)),
    Route("/api/inventory/movements", route(replenish, write=True), methods=["POST"]),
    Route("/api/simulation/status", route(admin_status)),
    Route("/api/simulation/settings", route(settings, write=True), methods=["PATCH"]),
    Route("/api/simulation/start", toggle(True), methods=["POST"]),
    Route("/api/simulation/stop", toggle(False), methods=["POST"]),
    Route("/api/simulation/run", route(run, write=True), methods=["POST"]),
    Route("/api/historical/imports", route(historical, write=True, upload=True), methods=["POST"]),
    Route("/api/historical/imports/{id:int}", route(historical_detail)),
    Route("/api/analytics/overview", route(overview, admin=False)),
    Route("/api/analytics/products", ranking("produto")),
    Route("/api/analytics/sellers", ranking("vendedor")),
    Route("/api/bases/growth", route(describe, admin=False)),
    Route("/api/bases/growth/analise", route(overview, admin=False)),
    Route("/api/bases/growth/export/{kind}", route(export, admin=False)),
]
