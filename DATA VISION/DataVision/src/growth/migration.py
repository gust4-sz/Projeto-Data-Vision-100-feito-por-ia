"""Migração idempotente de CSVs históricos DataVision."""
import argparse
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, select

from security.file_security import LIMITE_UPLOAD_BYTES, normalizar_nome_arquivo_upload
from src.data_cleaner import processar_dados
from src.data_loader import carregar_upload

from .connection import backup_dir, engine, lock_writes
from .schema import categories, imports, inventory, products, sale_items, sales, sellers
from .service import MAX_LINE_CENTS, MAX_PRODUCTS, MAX_QUANTITY, MAX_SALES, Conflict, cents, put, text
from .simulation import lookup


def migrate(connection, filename, content, namespace, backups):
    namespace = text(namespace, "Origem histórica", 80).casefold()
    if not all(character.isascii() and (character.isalnum() or character in "_-") for character in namespace):
        raise ValueError("Use letras ASCII, números, hífen ou sublinhado na origem histórica.")
    filename = normalizar_nome_arquivo_upload(filename)
    if not filename.lower().endswith(".csv"):
        raise ValueError("O histórico operacional aceita CSV com o esquema DataVision.")
    digest = hashlib.sha256(content).hexdigest()
    previous = connection.execute(select(imports).where(imports.c.namespace == namespace)).mappings().first()
    if previous:
        if previous["sha256"] != digest:
            raise Conflict("Esta origem já foi migrada com outro arquivo. Use uma origem distinta para um conjunto independente.")
        return {**previous["summary"], "reused": True}
    same_content = connection.execute(select(imports.c.summary).where(imports.c.sha256 == digest)).scalar_one_or_none()
    if same_content is not None:
        return {**same_content, "reused": True}
    raw = carregar_upload(filename, content)
    backups.mkdir(parents=True, exist_ok=True)
    backup = backups / f"{digest}.csv"
    if backup.exists():
        if hashlib.sha256(backup.read_bytes()).hexdigest() != digest:
            raise ValueError("O backup existente não corresponde ao arquivo de origem.")
    else:
        temporary = backups / f"{digest}-{uuid4().hex}.partial"
        try:
            with temporary.open("xb") as output:
                output.write(content)
            temporary.replace(backup)
        finally:
            temporary.unlink(missing_ok=True)
    valid, issues = processar_dados(raw)
    rejected = [{"id": str(row.id_venda), "reason": row.motivo_investigacao} for row in issues.itertuples()]
    if connection.scalar(select(func.count()).select_from(sales)) + len(valid) > MAX_SALES:
        raise Conflict("A importação excederia o limite de vendas.")
    prepared = []
    catalog_space = MAX_PRODUCTS - connection.scalar(select(func.count()).select_from(products))
    revenue = cost = quantity_sum = 0
    for row in valid.itertuples(index=False):
        try:
            quantity = int(row.quantidade)
            if not 0 < quantity <= MAX_QUANTITY:
                raise ValueError("Quantidade fora do limite operacional.")
            price = cents(row.preco_unitario)
            unit_cost = cents(row.custo_unitario, "Custo")
            if quantity * max(price, unit_cost) > MAX_LINE_CENTS:
                raise ValueError("Valor histórico fora do limite operacional.")
            reference = text(row.id_venda, "Identificador histórico", 140)
            product = text(row.produto, "Produto", 200)
            category = text(row.categoria, "Categoria")
            seller = text(row.vendedor, "Vendedor")
        except ValueError as error:
            rejected.append({"id": str(row.id_venda), "reason": str(error)})
            continue
        revenue += price * quantity
        cost += unit_cost * quantity
        quantity_sum += quantity
        prepared.append((reference, row.data.date(), product, category, seller, quantity, price, unit_cost))

    catalog = {}
    salespeople = {}
    for reference, sold_at, product, category, seller, quantity, price, unit_cost in prepared:
        key = (category, product)
        if key not in catalog:
            code = hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()
            category_id = lookup(connection, categories, "name", category)
            known = connection.scalar(select(products.c.id).where(products.c.sku == f"H-{code[:48]}"))
            if known is None:
                if catalog_space <= 0:
                    raise Conflict("A importação excederia o limite do catálogo.")
                known = put(connection, products, sku=f"H-{code[:48]}", name=product, category_id=category_id, active=False)
                catalog_space -= 1
                put(connection, inventory, product_id=known, quantity=0, minimum_stock=0)
            catalog[key] = known
        if seller not in salespeople:
            code = hashlib.sha256(seller.encode()).hexdigest()
            salespeople[seller] = lookup(connection, sellers, "code", f"H-{code}", name=seller)
        sale_id = put(connection, sales, reference=f"historical:{namespace}:{reference}", seller_id=salespeople[seller],
                      sale_date=sold_at, status="completed", source="historical")
        put(connection, sale_items, sale_id=sale_id, product_id=catalog[key], quantity=quantity,
            unit_price=price, unit_cost=unit_cost, discount=0, total_price=price * quantity,
            product_name=product, category_name=category, seller_name=seller)

    after = connection.execute(select(func.count(), func.coalesce(func.sum(sale_items.c.total_price), 0),
                                      func.coalesce(func.sum(sale_items.c.unit_cost * sale_items.c.quantity), 0),
                                      func.coalesce(func.sum(sale_items.c.quantity), 0))
        .select_from(sale_items.join(sales)).where(sales.c.reference.startswith(f"historical:{namespace}:", autoescape=True))).one()
    expected = (len(prepared), revenue, cost, quantity_sum)
    if tuple(after) != expected:
        raise RuntimeError("A reconciliação da migração falhou.")
    summary = {"filename": filename, "sha256": digest, "received": len(raw), "imported": len(prepared),
               "duplicatesRemoved": len(raw) - len(valid) - len(issues),
               "rejected": len(rejected), "issues": rejected, "before": list(expected), "after": [int(v) for v in after]}
    put(connection, imports, namespace=namespace, sha256=digest, summary=summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--backups", type=Path, default=backup_dir() / "csv")
    args = parser.parse_args()
    with args.file.open("rb") as source:
        content = source.read(LIMITE_UPLOAD_BYTES + 1)
    with engine().begin() as connection:
        lock_writes(connection)
        result = migrate(connection, args.file.name, content, args.namespace, args.backups)
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
