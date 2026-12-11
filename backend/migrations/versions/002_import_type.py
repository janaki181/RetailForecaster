"""Add import type to import jobs.

Revision ID: 002_import_type
Revises: 001_ingestion
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "002_import_type"
down_revision = "001_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("import_jobs")}
    if "import_type" not in columns:
        op.add_column(
            "import_jobs",
            sa.Column("import_type", sa.String(length=40), nullable=False, server_default="sales"),
        )


def downgrade() -> None:
    op.drop_column("import_jobs", "import_type")
