"""Add store profile and demand metadata."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "005_store_profiles"
down_revision = "004_shop_id_on_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("shops")}
    additions = {
        "location": sa.Column("location", sa.String(length=150), nullable=True),
        "profile": sa.Column("profile", sa.String(length=255), nullable=True),
        "demand_level": sa.Column("demand_level", sa.String(length=40), nullable=True),
        "demand_description": sa.Column("demand_description", sa.Text(), nullable=True),
    }
    for name, column in additions.items():
        if name not in columns:
            op.add_column("shops", column)


def downgrade() -> None:
    for column in ("demand_description", "demand_level", "profile", "location"):
        op.drop_column("shops", column)
