import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from src.connectors.base import ConnectorAuthError
from src.core.job_worker import register_handler
from src.models.connector import ConnectorStatus
from src.models.job import Job, JobStatus, JobType
from src.repositories.connector_repository import ConnectorRepository
from src.repositories.job_repository import JobRepository
from src.services.connector_svc import ConnectorService
from src.services.relationship_svc import RelationshipService

# Vercel Hobby caps a function at 300s; leave headroom for the response and
# for one in-flight Voyage request finishing past the step's deadline.
WORK_STEP_SECONDS = 200
# A fetch can't outlive Vercel's 300s cap, so a job still unfetched after this
# long was claimed by a function that died; 60s of slack avoids requeueing one
# that is just committing.
STALE_FETCH_AFTER = timedelta(seconds=360)
MAX_FETCH_ATTEMPTS = 3

_JOB_TYPE_FOR_SOURCE = {
    "github": JobType.ingest_github,
    "notion": JobType.ingest_notion,
}


class IngestionService:
    def __init__(self, session: AsyncSession):
        self._session = session
        self._jobs = JobRepository(session)
        self._connectors = ConnectorRepository(session)

    async def trigger(self, workspace_id: uuid.UUID, connector_id: uuid.UUID) -> Job:
        connector = await self._connectors.get_by_id(workspace_id, connector_id)
        if connector is None:
            raise ValueError(f"No connector {connector_id} in workspace {workspace_id}")
        await self._connectors.update_status(connector, ConnectorStatus.ingesting)
        job_type = _JOB_TYPE_FOR_SOURCE[connector.source_system]
        return await self._jobs.enqueue(workspace_id, connector_id, job_type)

    async def work(self, workspace_id: uuid.UUID) -> tuple[Job | None, int | None]:
        """Advances the workspace's active ingestion job by one time-boxed
        step (ADR-005): Vercel functions only run while serving a request, so
        the frontend calls this repeatedly while ingestion is in progress
        instead of relying on a background worker. Returns the job (None if
        nothing is active) and how many artifacts still need embedding (None
        until the fetch step has finished)."""
        job = await self._jobs.get_active(workspace_id)
        if job is None:
            return None, None
        connector = await self._connectors.get_by_id(workspace_id, job.connector_id)
        if connector is None:
            await self._jobs.mark_failed(job, f"Connector {job.connector_id} not found")
            return job, None

        deadline = time.monotonic() + WORK_STEP_SECONDS
        try:
            if job.status == JobStatus.queued:
                if await self._jobs.claim(job):
                    await ConnectorService(self._session).fetch_unembedded(workspace_id, connector)
                    job.fetched_at = datetime.now(UTC)
                    await self._session.commit()
                return job, None

            if job.fetched_at is None:
                await self._recover_stale_fetch(job)
                return job, None

            remaining = await ConnectorService(self._session).embed_pending(
                workspace_id, connector.source_system, deadline
            )
            if remaining == 0:
                await RelationshipService(self._session).extract_for_workspace(workspace_id)
                await self._connectors.update_status(
                    connector, ConnectorStatus.complete, last_ingested_at=datetime.now(UTC)
                )
                await self._jobs.mark_complete(job)
            return job, remaining
        except ConnectorAuthError as exc:
            await self._reset_after_failure(job, connector)
            await self._connectors.update_status(
                connector, ConnectorStatus.needs_reconnect, error_message=str(exc)
            )
            await self._jobs.mark_failed(job, str(exc))
            return job, None
        except Exception as exc:  # noqa: BLE001 — surface any failure on the connector, as the worker does
            await self._reset_after_failure(job, connector)
            await self._connectors.update_status(
                connector, ConnectorStatus.failed, error_message=str(exc)
            )
            await self._jobs.mark_failed(job, str(exc))
            return job, None

    async def _reset_after_failure(self, job: Job, connector) -> None:
        """Drops the failed step's half-staged rows and reloads the two
        objects, which a rollback leaves expired."""
        await self._session.rollback()
        await self._session.refresh(job)
        await self._session.refresh(connector)

    async def _recover_stale_fetch(self, job: Job) -> None:
        """A fetch step that hit the function timeout never committed, so its
        job is left running with no fetched_at. Retry it, up to a limit."""
        if job.started_at and datetime.now(UTC) - job.started_at > STALE_FETCH_AFTER:
            if job.attempts < MAX_FETCH_ATTEMPTS:
                await self._jobs.requeue(job)
            else:
                await self._jobs.mark_failed(job, "Fetching from the source kept timing out")


async def _handle_ingestion_job(job: Job, session: AsyncSession) -> None:
    """Registered with job_worker (T022) — this is what the in-process poller
    actually runs for ingest_github/ingest_notion jobs."""
    connector_repo = ConnectorRepository(session)
    connector = await connector_repo.get_by_id(job.workspace_id, job.connector_id)
    if connector is None:
        raise ValueError(f"Connector {job.connector_id} not found for job {job.id}")

    try:
        await ConnectorService(session).ingest(job.workspace_id, connector)
        await RelationshipService(session).extract_for_workspace(job.workspace_id)
        await connector_repo.update_status(
            connector, ConnectorStatus.complete, last_ingested_at=datetime.now(UTC)
        )
    except ConnectorAuthError as exc:
        # T055: distinguish "the credential itself is bad" from other
        # failures — the user's next step is genuinely different (reconnect
        # with a new token, not just retry the same one).
        await connector_repo.update_status(
            connector, ConnectorStatus.needs_reconnect, error_message=str(exc)
        )
        raise
    except Exception as exc:
        # Surface the failure on the connector too, not just the job row, so
        # GET /connectors/{id}/status reflects it.
        await connector_repo.update_status(
            connector, ConnectorStatus.failed, error_message=str(exc)
        )
        raise


register_handler(JobType.ingest_github, _handle_ingestion_job)
register_handler(JobType.ingest_notion, _handle_ingestion_job)
