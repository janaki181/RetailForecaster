"""Store shop ownership directly on users and retail records.

Revision ID: 004_shop_id_on_records
Revises: 003_product_shop_scope
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "004_shop_id_on_records"
down_revision = "003_product_shop_scope"
branch_labels = None
depends_on = None

TABLES = ("users", "sales", "inventory_logs", "demand_forecasts", "seasonal_patterns", "reorder_orders")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    for table in TABLES:
        columns = {column["name"] for column in inspect(bind).get_columns(table)}
        if "shop_id" not in columns:
            op.add_column(table, sa.Column("shop_id", sa.Integer(), nullable=True))

    # Use each user's existing membership where available; legacy unassigned users
    # are attached to the migration's default shop.
    bind.execute(sa.text("UPDATE users SET shop_id = (SELECT shop_id FROM shop_members WHERE shop_members.user_id = users.id ORDER BY created_at LIMIT 1) WHERE shop_id IS NULL"))
    bind.execute(sa.text("UPDATE users SET shop_id = (SELECT id FROM shops WHERE name = 'Default Store' LIMIT 1) WHERE shop_id IS NULL"))
    for table in ("sales", "inventory_logs", "demand_forecasts", "seasonal_patterns", "reorder_orders"):
        bind.execute(sa.text(f"UPDATE {table} SET shop_id = (SELECT shop_id FROM products WHERE products.id = {table}.product_id) WHERE shop_id IS NULL"))
    for table in TABLES:
        indexes = {index["name"] for index in inspect(bind).get_indexes(table)}
        name = f"ix_{table}_shop_id"
        if name not in indexes:
            op.create_index(name, table, ["shop_id"])


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_index(f"ix_{table}_shop_id", table_name=table)
        op.drop_column(table, "shop_id")
