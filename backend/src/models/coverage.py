import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.core.db import Base


class RunStatus(enum.StrEnum):
    running = "running"
    complete = "complete"


class CoverageStatus(enum.StrEnum):
    pending = "pending"
    done = "done"
    partial = "partial"
    missing = "missing"
    needs_human = "needs_human"


class CoverageRun(Base):
    """One coverage pass over one spec (specs/004, ADR-010). A point-in-time judgment, kept
    apart from the artifact graph so it can be repeated or discarded freely."""

    __tablename__ = "coverage_runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'complete')", name="ck_coverage_run_status"),
        Index("ix_coverage_runs_workspace_spec", "workspace_id", "spec_ref", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    # A repository path ("specs/003-x/spec.md") or "notion:<artifact uuid>".
    spec_ref: Mapped[str] = mapped_column(String, nullable=False)
    spec_title: Mapped[str] = mapped_column(String, nullable=False)
    spec_url: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default=RunStatus.running)
    vector_search: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RequirementCoverage(Base):
    __tablename__ = "requirement_coverage"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'done', 'partial', 'missing', 'needs_human')",
            name="ck_requirement_coverage_status",
        ),
        UniqueConstraint("run_id", "req_key", name="uq_requirement_coverage_key"),
        Index("ix_requirement_coverage_run_status", "run_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("coverage_runs.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    req_key: Mapped[str] = mapped_column(String, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    line: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default=CoverageStatus.pending)
    reason: Mapped[str | None] = mapped_column(Text)
    # [{artifact_id, title, source_url, artifact_type, origin, why}] — origin is "explicit"
    # or "inferred" (Principle II), never blended.
    evidence: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # [{task_id, done}] — the spec author's claim from tasks.md (FR-014), never the status.
    task_claims: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    judged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
