"""Add a per-shop stockout-soon threshold."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "006_shop_stockout_threshold"
down_revision = "005_store_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("shops")}
    if "stockout_soon_days" not in columns:
        op.add_column("shops", sa.Column("stockout_soon_days", sa.Integer(), nullable=False, server_default="15"))


def downgrade() -> None:
    op.drop_column("shops", "stockout_soon_days")
