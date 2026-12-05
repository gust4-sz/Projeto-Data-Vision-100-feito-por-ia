"""Esquema operacional inicial, compartilhado com a revisão Alembic 0001."""
from unicodedata import normalize

from sqlalchemy import (
    JSON, BigInteger, Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey,
    Index, Integer, MetaData, Numeric, String, Table, Text, UniqueConstraint, func,
)
from sqlalchemy.sql import false, true

metadata = MetaData(naming_convention={"ix": "ix_%(table_name)s_%(column_0_name)s",
                                      "ck": "ck_%(table_name)s_%(constraint_name)s"})
money = BigInteger  # Valores inteiros em centavos, inclusive no SQLite.


def pk():
    return Column("id", Integer, primary_key=True)


def fk(name, target, nullable=False, index=True):
    return Column(name, Integer, ForeignKey(target, ondelete="RESTRICT"), nullable=nullable, index=index)


def timestamp(name="created_at", nullable=False):
    return Column(name, DateTime(timezone=True), nullable=nullable,
                  server_default=None if nullable else func.now())


def check(expression, name):
    return CheckConstraint(expression, name=name)


def category_key(value):
    return " ".join(normalize("NFKC", value).casefold().split())


categories = Table("categories", metadata, pk(), Column("name", String(120), nullable=False),
                   Column("name_key", String(384), nullable=False, unique=True,
                          default=lambda context: category_key(context.get_current_parameters()["name"])),
                   Column("description", Text), timestamp())
sellers = Table("sellers", metadata, pk(), Column("code", String(100), nullable=False, unique=True),
                Column("name", String(120), nullable=False), Column("department", String(120)),
                Column("active", Boolean, nullable=False, server_default=true()), timestamp())
customers = Table("customers", metadata, pk(), Column("code", String(100), nullable=False, unique=True),
                  Column("name", String(120), nullable=False), Column("region", String(80)),
                  Column("simulated", Boolean, nullable=False, server_default=false()), timestamp())
products = Table("products", metadata, pk(), Column("sku", String(64), nullable=False, unique=True),
                 Column("name", String(200), nullable=False), Column("description", Text),
                 fk("category_id", "categories.id"), Column("brand", String(120)),
                 Column("cost_price", money), Column("sale_price", money),
                 Column("active", Boolean, nullable=False, server_default=true()),
                 Column("simulated", Boolean, nullable=False, server_default=false()), timestamp(),
                 timestamp("updated_at"), check("cost_price >= 0 AND sale_price >= 0", "prices"))
inventory = Table("inventory", metadata, pk(), fk("product_id", "products.id", index=False),
                  Column("quantity", Integer, nullable=False), Column("minimum_stock", Integer, nullable=False),
                  timestamp("updated_at"), UniqueConstraint("product_id"),
                  check("quantity >= 0 AND minimum_stock >= 0", "nonnegative"))
sales = Table("sales", metadata, pk(), Column("reference", String(240), nullable=False, unique=True),
              Column("request_hash", String(64)),
              fk("seller_id", "sellers.id"), fk("customer_id", "customers.id", nullable=True),
              Column("sale_date", Date, nullable=False, index=True),
              Column("status", String(20), nullable=False), Column("payment_method", String(40)),
              Column("source", String(20), nullable=False), Column("scenario", String(40)), timestamp(),
              check("status = 'completed'", "status"), check("source IN ('manual','simulation','historical')", "source"))
sale_items = Table("sale_items", metadata, pk(), fk("sale_id", "sales.id", index=False), fk("product_id", "products.id"),
                   Column("quantity", Integer, nullable=False), Column("unit_price", money, nullable=False),
                   Column("unit_cost", money), Column("discount", money, nullable=False),
                   Column("total_price", money, nullable=False),
                   Column("product_name", String(200), nullable=False), Column("category_name", String(120), nullable=False),
                   Column("seller_name", String(120), nullable=False),
                   UniqueConstraint("sale_id", "product_id"),
                   check("quantity > 0 AND unit_price >= 0 AND discount >= 0 AND total_price >= 0 AND unit_cost >= 0", "amounts"),
                   check("total_price = quantity * unit_price - discount", "total"))
inventory_movements = Table("inventory_movements", metadata, pk(), fk("product_id", "products.id"),
                            Column("movement_type", String(20), nullable=False),
                            Column("quantity", Integer, nullable=False),
                            fk("reference_id", "sales.id", nullable=True), timestamp(),
                            check("(movement_type IN ('initial','replenishment') AND quantity > 0) OR "
                                  "(movement_type = 'sale' AND quantity < 0 AND reference_id IS NOT NULL)", "direction"))
price_history = Table("price_history", metadata, pk(), fk("product_id", "products.id"),
                      Column("previous_price", money), Column("new_price", money, nullable=False),
                      timestamp("changed_at"), check("previous_price >= 0 AND new_price >= 0", "prices"))
generation_logs = Table("generation_logs", metadata, pk(), Column("run_key", String(100), nullable=False, unique=True),
                        timestamp("execution_date"), Column("scheduled", Boolean, nullable=False),
                        Column("scenario", String(40), nullable=False),
                        Column("generated_products", Integer, nullable=False),
                        Column("generated_sales", Integer, nullable=False),
                        Column("execution_status", String(20), nullable=False),
                        Column("execution_duration", Numeric(12, 3), nullable=False),
                        Column("error_message", String(200)),
                        check("execution_status IN ('success','failed')", "status"))
simulation = Table("simulation_settings", metadata, pk(), Column("settings", JSON, nullable=False),
                   Column("revision", BigInteger, nullable=False, server_default="0"),
                   timestamp("next_run", nullable=True), timestamp("heartbeat", nullable=True),
                   check("id = 1", "singleton"))
imports = Table("historical_imports", metadata, pk(), Column("namespace", String(80), nullable=False, unique=True),
                Column("sha256", String(64), nullable=False, unique=True), Column("summary", JSON, nullable=False), timestamp())
Index("ix_sales_source_date", sales.c.source, sales.c.sale_date)
Index("ix_sales_created_at", sales.c.created_at)
Index("ix_sale_items_product_snapshot", sale_items.c.product_name)
Index("ix_sale_items_category_snapshot", sale_items.c.category_name)
Index("ix_sale_items_seller_snapshot", sale_items.c.seller_name)
