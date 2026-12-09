import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.core.db import Base


class JobType(enum.StrEnum):
    ingest_github = "ingest_github"
    ingest_notion = "ingest_notion"


class JobStatus(enum.StrEnum):
    queued = "queued"
    running = "running"
    complete = "complete"
    failed = "failed"


class Job(Base):
    """Backs the Postgres-based ingestion queue (ADR-001) — an in-process
    poller (core/job_worker.py) claims the oldest queued row rather than
    using a separate Redis/Celery worker, to stay inside the $10 budget
    (research.md §1)."""

    __tablename__ = "jobs"
    __table_args__ = (
        Index(
            "uq_jobs_one_active_per_connector",
            "connector_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    connector_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False
    )
    job_type: Mapped[JobType] = mapped_column(Enum(JobType, name="job_type"), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus, name="job_status"), nullable=False, default=JobStatus.queued
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set in the same commit as the fetched (not yet embedded) artifacts, so
    # step-wise ingestion (ADR-009) can tell "fetch finished" from "a fetch
    # step died mid-way and left nothing behind".
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Earliest time a queued job may be claimed; null means now.
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
