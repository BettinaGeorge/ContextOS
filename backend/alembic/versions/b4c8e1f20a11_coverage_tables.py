"""coverage_runs and requirement_coverage for the spec coverage map (specs/004, ADR-010)

Revision ID: b4c8e1f20a11
Revises: 7c1e2a9b4d10
Create Date: 2026-12-10 00:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b4c8e1f20a11"
down_revision: str | None = "7c1e2a9b4d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "coverage_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("spec_ref", sa.String(), nullable=False),
        sa.Column("spec_title", sa.String(), nullable=False),
        sa.Column("spec_url", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("vector_search", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('running', 'complete')", name="ck_coverage_run_status"),
    )
    op.create_index(
        "ix_coverage_runs_workspace_spec",
        "coverage_runs",
        ["workspace_id", "spec_ref", "created_at"],
    )
    op.create_table(
        "requirement_coverage",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("coverage_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("req_key", sa.String(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
        sa.Column("task_claims", postgresql.JSONB(), nullable=False),
        sa.Column("judged_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'done', 'partial', 'missing', 'needs_human')",
            name="ck_requirement_coverage_status",
        ),
        sa.UniqueConstraint("run_id", "req_key", name="uq_requirement_coverage_key"),
    )
    op.create_index(
        "ix_requirement_coverage_run_status", "requirement_coverage", ["run_id", "status"]
    )
    # Every other table has RLS on (docs/HANDOFF.md): the backend connects as the table
    # owner and is unaffected, while the public anon key can't read these rows.
    op.execute("ALTER TABLE coverage_runs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE requirement_coverage ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_requirement_coverage_run_status", table_name="requirement_coverage")
    op.drop_table("requirement_coverage")
    op.drop_index("ix_coverage_runs_workspace_spec", table_name="coverage_runs")
    op.drop_table("coverage_runs")
