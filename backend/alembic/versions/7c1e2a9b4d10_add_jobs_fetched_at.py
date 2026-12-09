"""add jobs.fetched_at for step-wise ingestion on Vercel (ADR-009)

Revision ID: 7c1e2a9b4d10
Revises: a7d3c91e5b20
Create Date: 2026-12-07 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7c1e2a9b4d10"
down_revision: str | None = "a7d3c91e5b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "fetched_at")
