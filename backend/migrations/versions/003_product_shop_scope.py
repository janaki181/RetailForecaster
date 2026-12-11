"""Assign products to a shop for tenant scoped access.

Revision ID: 003_product_shop_scope
Revises: 002_import_type
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "003_product_shop_scope"
down_revision = "002_import_type"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "shop_id" not in {c["name"] for c in inspector.get_columns("products")}:
        op.add_column("products", sa.Column("shop_id", sa.Integer(), nullable=True))
    bind.execute(sa.text("INSERT INTO shops (name, created_at) SELECT 'Default Store', CURRENT_TIMESTAMP WHERE NOT EXISTS (SELECT 1 FROM shops WHERE name = 'Default Store')"))
    default_shop_id = bind.execute(sa.text("SELECT id FROM shops WHERE name = 'Default Store'")).scalar()
    bind.execute(sa.text("UPDATE products SET shop_id = :shop_id WHERE shop_id IS NULL"), {"shop_id": default_shop_id})
    indexes = {i["name"] for i in inspect(bind).get_indexes("products")}
    if "ix_products_shop_id" not in indexes:
        op.create_index("ix_products_shop_id", "products", ["shop_id"])


def downgrade() -> None:
    op.drop_index("ix_products_shop_id", table_name="products")
    op.drop_column("products", "shop_id")
