"""Operações comerciais transacionais. O chamador controla o commit."""
import hashlib
import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, insert, select, update

from .schema import categories, customers, inventory, inventory_movements, price_history, products, sale_items, sales, sellers, simulation

MAX_QUANTITY = 1_000_000
MAX_CENTS = 100_000_000
MAX_SALES = 1_000_000
MAX_PRODUCTS = 100_000
MAX_LINE_CENTS = 100_000_000_000
BUSINESS_ZONE = ZoneInfo("America/Sao_Paulo")


class Conflict(ValueError):
    pass


class Missing(ValueError):
    pass


def text(value, label, limit=120, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit or "\x00" in value:
        raise ValueError(f"{label} deve conter de 1 a {limit} caracteres.")
    return value.strip()


def integer(value, label, low=0, high=MAX_QUANTITY):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} deve ser um inteiro entre {low} e {high}.")
    return value


def identifier(value, label):
    return integer(value, label, 1, 2_147_483_647)


def boolean(value, label):
    if not isinstance(value, bool):
        raise ValueError(f"{label} deve ser verdadeiro ou falso.")
    return value


def validate_fields(payload, allowed):
    if payload.keys() - set(allowed):
        raise ValueError("A solicitação contém campos desconhecidos.")


def cents(value, label="Preço", high=MAX_CENTS):
    try:
        parsed = Decimal(str(value))
        if parsed.is_finite() and 0 <= parsed <= Decimal(high) / 100:
            scaled = parsed * 100
            if scaled == scaled.to_integral_value():
                return int(scaled)
    except (InvalidOperation, ValueError):
        pass
    raise ValueError(f"{label} deve ser um valor positivo ou zero com até duas casas decimais.")


def decimal_string(value):
    return None if value is None else format(Decimal(value) / 100, ".2f")


def put(connection, table, **values):
    return connection.execute(insert(table).values(**values).returning(table.c.id)).scalar_one()


def get(connection, table, item_id):
    identifier(item_id, "Identificador")
    row = connection.execute(select(table).where(table.c.id == item_id)).mappings().first()
    if row is None:
        raise Missing("Registro não encontrado.")
    return row


def named(connection, table, payload):
    validate_fields(payload, ("name", "description") if table is categories else ("name", "code", "department"))
    name = text(payload.get("name"), "Nome")
    values = {"name": name}
    if table is categories:
        values["description"] = text(payload.get("description"), "Descrição", 2000, optional=True)
    else:
        values.update(code=text(payload.get("code"), "Código", 100).upper(),
                      department=text(payload.get("department"), "Departamento", optional=True))
    return put(connection, table, **values)


def create_product(connection, payload, simulated=False):
    validate_fields(payload, ("sku", "name", "description", "category_id", "brand", "cost_price",
                              "sale_price", "minimum_stock", "quantity"))
    capacity = connection.scalar(select(simulation.c.settings).where(simulation.c.id == 1))
    limit = min(MAX_PRODUCTS, capacity.get("max_total_products", 10_000))
    if connection.scalar(select(func.count()).select_from(products)) >= limit:
        raise Conflict("O catálogo atingiu o limite configurado.")
    category = identifier(payload.get("category_id"), "Categoria")
    get(connection, categories, category)
    product_id = put(
        connection, products,
        sku=text(payload.get("sku"), "SKU", 64).upper(),
        name=text(payload.get("name"), "Nome", 200),
        description=text(payload.get("description"), "Descrição", 2000, optional=True),
        category_id=category,
        brand=text(payload.get("brand"), "Marca", optional=True),
        cost_price=cents(payload.get("cost_price"), "Custo"),
        sale_price=cents(payload.get("sale_price")),
        simulated=simulated,
    )
    put(connection, inventory, product_id=product_id, quantity=0,
        minimum_stock=integer(payload.get("minimum_stock", 5), "Estoque mínimo"))
    stock = integer(payload.get("quantity", 0), "Estoque inicial")
    if stock:
        move_stock(connection, product_id, stock, "initial")
    return product_id


def edit_product(connection, product_id, payload):
    validate_fields(payload, ("name", "description", "category_id", "brand", "cost_price", "sale_price",
                              "active", "minimum_stock"))
    if not payload:
        raise ValueError("Informe ao menos um campo do produto.")
    current = get(connection, products, product_id)
    values = {}
    for key, limit in (("name", 200), ("description", 2000), ("brand", 120)):
        if key in payload:
            values[key] = text(payload[key], key, limit, optional=key != "name")
    for key in ("cost_price", "sale_price"):
        if key in payload:
            values[key] = cents(payload[key])
    if "category_id" in payload:
        values["category_id"] = identifier(payload["category_id"], "Categoria")
        get(connection, categories, values["category_id"])
    if "active" in payload:
        values["active"] = boolean(payload["active"], "Ativo")
    if "minimum_stock" in payload:
        minimum = integer(payload["minimum_stock"], "Estoque mínimo")
        connection.execute(update(inventory).where(inventory.c.product_id == product_id)
                           .values(minimum_stock=minimum, updated_at=func.now()))
    if "sale_price" in values and values["sale_price"] != current["sale_price"]:
        put(connection, price_history, product_id=product_id,
            previous_price=current["sale_price"], new_price=values["sale_price"])
    if values:
        connection.execute(update(products).where(products.c.id == product_id).values(**values, updated_at=func.now()))
    return product_id


def move_stock(connection, product_id, quantity, kind, sale_id=None):
    new_quantity = inventory.c.quantity + quantity
    result = connection.execute(update(inventory).where(
        inventory.c.product_id == product_id, new_quantity.between(0, MAX_QUANTITY),
    ).values(quantity=new_quantity, updated_at=func.now()))
    if result.rowcount != 1:
        raise Conflict("Estoque insuficiente, indisponível ou acima do limite.")
    return put(connection, inventory_movements, product_id=product_id, movement_type=kind,
               quantity=quantity, reference_id=sale_id)


def record_sale(connection, payload, source="manual", scenario=None):
    validate_fields(payload, ("reference", "seller_id", "customer_id", "sale_date", "payment_method", "items"))
    reference = text(payload.get("reference"), "Referência de idempotência", 180)
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    existing = connection.execute(select(sales.c.id, sales.c.request_hash)
                                  .where(sales.c.reference == f"{source}:{reference}")).first()
    if existing:
        if existing.request_hash != fingerprint:
            raise Conflict("A referência da venda já foi usada com outros dados.")
        return existing.id
    if connection.scalar(select(func.count()).select_from(sales)) >= MAX_SALES:
        raise Conflict("A base atingiu o limite de vendas.")
    seller = get(connection, sellers, identifier(payload.get("seller_id"), "Vendedor"))
    if not seller["active"]:
        raise Conflict("Vendedor inativo.")
    customer_id = payload.get("customer_id")
    if customer_id is not None:
        get(connection, customers, identifier(customer_id, "Cliente"))
    value = payload.get("sale_date")
    today = datetime.now(BUSINESS_ZONE).date()
    sale_date = date.fromisoformat(value) if isinstance(value, str) else today if value is None else None
    if sale_date is None or sale_date > today:
        raise ValueError("Informe uma data de venda válida até hoje.")
    items = payload.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise ValueError("Informe de 1 a 50 itens na venda.")
    unique = set()
    sale_id = put(connection, sales, reference=f"{source}:{reference}", request_hash=fingerprint,
                  seller_id=seller["id"], customer_id=customer_id, sale_date=sale_date,
                  status="completed", payment_method=text(payload.get("payment_method"), "Pagamento", 40, optional=True),
                  source=source, scenario=scenario)
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Cada item deve informar produto e quantidade.")
        validate_fields(item, ("product_id", "quantity", "discount"))
        product_id = identifier(item.get("product_id"), "Produto")
        if product_id in unique:
            raise ValueError("Informe cada produto uma única vez na venda.")
        unique.add(product_id)
        product = get(connection, products, product_id)
        if not product["active"] or product["sale_price"] is None:
            raise Conflict("Produto inativo ou sem preço atual.")
        quantity = integer(item.get("quantity"), "Quantidade", 1)
        subtotal = product["sale_price"] * quantity
        if max(subtotal, (product["cost_price"] or 0) * quantity) > MAX_LINE_CENTS:
            raise ValueError("O valor da linha de venda excede o limite operacional.")
        discount = cents(item.get("discount", 0), "Desconto", subtotal)
        move_stock(connection, product_id, -quantity, "sale", sale_id)
        category = get(connection, categories, product["category_id"])
        put(connection, sale_items, sale_id=sale_id, product_id=product_id, quantity=quantity,
            unit_price=product["sale_price"], unit_cost=product["cost_price"], discount=discount,
            total_price=subtotal - discount, product_name=product["name"], category_name=category["name"],
            seller_name=seller["name"])
    return sale_id


def as_json(row):
    result = {}
    for key, value in row.items():
        if key in {"cost_price", "sale_price", "unit_price", "unit_cost", "discount", "total_price",
                   "previous_price", "new_price"}:
            result[key] = decimal_string(value)
        elif isinstance(value, datetime):
            result[key] = (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()
        elif isinstance(value, date):
            result[key] = value.isoformat()
        elif isinstance(value, Decimal):
            result[key] = float(value)
        else:
            result[key] = value
    return result
