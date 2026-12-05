"""Cria a base operacional sem alterar o acervo legado."""

from alembic import op
import sqlalchemy as sa

revision = "0001_growth"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('categories',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('name_key', sa.String(length=384), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name_key')
    )
    op.create_table('customers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=100), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('region', sa.String(length=80), nullable=True),
        sa.Column('simulated', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('generation_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('run_key', sa.String(length=100), nullable=False),
        sa.Column('execution_date', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('scheduled', sa.Boolean(), nullable=False),
        sa.Column('scenario', sa.String(length=40), nullable=False),
        sa.Column('generated_products', sa.Integer(), nullable=False),
        sa.Column('generated_sales', sa.Integer(), nullable=False),
        sa.Column('execution_status', sa.String(length=20), nullable=False),
        sa.Column('execution_duration', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column('error_message', sa.String(length=200), nullable=True),
        sa.CheckConstraint("execution_status IN ('success','failed')", name=op.f('ck_generation_logs_status')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('run_key')
    )
    op.create_table('historical_imports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('namespace', sa.String(length=80), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('summary', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('namespace'),
        sa.UniqueConstraint('sha256')
    )
    op.create_table('sellers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=100), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('department', sa.String(length=120), nullable=True),
        sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('simulation_settings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('settings', sa.JSON(), nullable=False),
        sa.Column('revision', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('next_run', sa.DateTime(timezone=True), nullable=True),
        sa.Column('heartbeat', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('id = 1', name=op.f('ck_simulation_settings_singleton')),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('products',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sku', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category_id', sa.Integer(), nullable=False),
        sa.Column('brand', sa.String(length=120), nullable=True),
        sa.Column('cost_price', sa.BigInteger(), nullable=True),
        sa.Column('sale_price', sa.BigInteger(), nullable=True),
        sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('simulated', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('cost_price >= 0 AND sale_price >= 0', name=op.f('ck_products_prices')),
        sa.ForeignKeyConstraint(['category_id'], ['categories.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sku')
    )
    op.create_index(op.f('ix_products_category_id'), 'products', ['category_id'], unique=False)
    op.create_table('sales',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reference', sa.String(length=240), nullable=False),
        sa.Column('request_hash', sa.String(length=64), nullable=True),
        sa.Column('seller_id', sa.Integer(), nullable=False),
        sa.Column('customer_id', sa.Integer(), nullable=True),
        sa.Column('sale_date', sa.Date(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('payment_method', sa.String(length=40), nullable=True),
        sa.Column('source', sa.String(length=20), nullable=False),
        sa.Column('scenario', sa.String(length=40), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("source IN ('manual','simulation','historical')", name=op.f('ck_sales_source')),
        sa.CheckConstraint("status = 'completed'", name=op.f('ck_sales_status')),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['seller_id'], ['sellers.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference')
    )
    op.create_index('ix_sales_created_at', 'sales', ['created_at'], unique=False)
    op.create_index(op.f('ix_sales_customer_id'), 'sales', ['customer_id'], unique=False)
    op.create_index(op.f('ix_sales_sale_date'), 'sales', ['sale_date'], unique=False)
    op.create_index(op.f('ix_sales_seller_id'), 'sales', ['seller_id'], unique=False)
    op.create_index('ix_sales_source_date', 'sales', ['source', 'sale_date'], unique=False)
    op.create_table('inventory',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('minimum_stock', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('quantity >= 0 AND minimum_stock >= 0', name=op.f('ck_inventory_nonnegative')),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('product_id')
    )
    op.create_table('inventory_movements',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('movement_type', sa.String(length=20), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('reference_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("(movement_type IN ('initial','replenishment') AND quantity > 0) OR (movement_type = 'sale' AND quantity < 0 AND reference_id IS NOT NULL)", name=op.f('ck_inventory_movements_direction')),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['reference_id'], ['sales.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_inventory_movements_product_id'), 'inventory_movements', ['product_id'], unique=False)
    op.create_index(op.f('ix_inventory_movements_reference_id'), 'inventory_movements', ['reference_id'], unique=False)
    op.create_table('price_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('previous_price', sa.BigInteger(), nullable=True),
        sa.Column('new_price', sa.BigInteger(), nullable=False),
        sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('previous_price >= 0 AND new_price >= 0', name=op.f('ck_price_history_prices')),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_price_history_product_id'), 'price_history', ['product_id'], unique=False)
    op.create_table('sale_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sale_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('unit_price', sa.BigInteger(), nullable=False),
        sa.Column('unit_cost', sa.BigInteger(), nullable=True),
        sa.Column('discount', sa.BigInteger(), nullable=False),
        sa.Column('total_price', sa.BigInteger(), nullable=False),
        sa.Column('product_name', sa.String(length=200), nullable=False),
        sa.Column('category_name', sa.String(length=120), nullable=False),
        sa.Column('seller_name', sa.String(length=120), nullable=False),
        sa.CheckConstraint('quantity > 0 AND unit_price >= 0 AND discount >= 0 AND total_price >= 0 AND unit_cost >= 0', name=op.f('ck_sale_items_amounts')),
        sa.CheckConstraint('total_price = quantity * unit_price - discount', name=op.f('ck_sale_items_total')),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['sale_id'], ['sales.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sale_id', 'product_id')
    )
    op.create_index('ix_sale_items_category_snapshot', 'sale_items', ['category_name'], unique=False)
    op.create_index(op.f('ix_sale_items_product_id'), 'sale_items', ['product_id'], unique=False)
    op.create_index('ix_sale_items_product_snapshot', 'sale_items', ['product_name'], unique=False)
    op.create_index('ix_sale_items_seller_snapshot', 'sale_items', ['seller_name'], unique=False)
    settings = sa.table("simulation_settings", sa.column("id", sa.Integer), sa.column("settings", sa.JSON))
    op.bulk_insert(settings, [{"id": 1, "settings": {}}])


def downgrade():
    raise RuntimeError("Restaure um backup para remover a base operacional.")
