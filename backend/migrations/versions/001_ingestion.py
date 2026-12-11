"""Add ingestion jobs and staging tables.

Revision ID: 001_ingestion
Revises:
Create Date: 2026-11-19
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "001_ingestion"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    if "import_jobs" not in inspector.get_table_names():
        op.create_table(
            "import_jobs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("shop_id", sa.Integer(), sa.ForeignKey("shops.id", ondelete="CASCADE"), nullable=False),
            sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("filename", sa.String(length=255), nullable=False),
            sa.Column("file_hash", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="pending"),
            sa.Column("total_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("accepted_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("rejected_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("shop_id", "file_hash", name="uq_shop_import_file_hash"),
        )

    if "import_staging_rows" not in inspector.get_table_names():
        op.create_table(
            "import_staging_rows",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("import_id", sa.Integer(), sa.ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False),
            sa.Column("row_number", sa.Integer(), nullable=False),
            sa.Column("raw_values", sa.Text(), nullable=False),
            sa.Column("parsed_values", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="pending"),
            sa.Column("reason_code", sa.String(length=120), nullable=True),
        )

    sales_columns = {column["name"] for column in inspector.get_columns("sales")}
    if "import_id" not in sales_columns:
        op.add_column("sales", sa.Column("import_id", sa.Integer(), sa.ForeignKey("import_jobs.id", ondelete="SET NULL"), nullable=True))
    if "row_hash" not in sales_columns:
        op.add_column("sales", sa.Column("row_hash", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("sales", "row_hash")
    op.drop_column("sales", "import_id")
    op.drop_table("import_staging_rows")
    op.drop_table("import_jobs")
