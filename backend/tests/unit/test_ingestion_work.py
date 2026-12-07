"""Step-wise ingestion (ADR-009): POST /ingest/work advances a job one
time-boxed step at a time, because Vercel functions can't run a background
polling loop."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from voyageai.error import RateLimitError

from src.connectors.base import ConnectorAuthError, NormalizedArtifact
from src.core.db import async_session_factory
from src.models.artifact import EMBEDDING_DIM
from src.models.connector import ConnectorStatus, SourceSystem
from src.models.job import JobStatus, JobType
from src.models.workspace import Workspace
from src.repositories.artifact_repository import ArtifactRepository
from src.repositories.connector_repository import ConnectorRepository
from src.repositories.job_repository import JobRepository
from src.services import connector_svc as connector_svc_module
from src.services import relationship_svc as relationship_svc_module
from src.services.ingestion_svc import IngestionService


class FakeVoyage:
    batch_size = 2
    rate_limited = False

    def leading_batch_size(self, texts):
        return min(self.batch_size, len(texts))

    def embed_batch_once(self, batch):
        if FakeVoyage.rate_limited:
            raise RateLimitError("slow down")
        return [[0.1] * EMBEDDING_DIM for _ in batch]


def _files(n):
    return [
        NormalizedArtifact(
            source_artifact_id=f"notes/{i}.md",
            artifact_type="document",
            title=f"Note {i}",
            content=f"content {i}",
            source_url=f"https://github.com/acme/widgets/blob/main/notes/{i}.md",
        )
        for i in range(n)
    ]


@pytest.fixture
def fakes(monkeypatch):
    FakeVoyage.rate_limited = False
    fetched = {"items": _files(5), "calls": 0}

    async def fake_fetch(self, connector, raw_token):
        fetched["calls"] += 1
        return fetched["items"]

    async def fake_extract(self, workspace_id):
        return 0

    monkeypatch.setattr(connector_svc_module, "VoyageClient", FakeVoyage)
    monkeypatch.setattr(connector_svc_module, "MIN_SECONDS_BETWEEN_REQUESTS", 0)
    monkeypatch.setattr(connector_svc_module.ConnectorService, "_fetch_normalized", fake_fetch)
    monkeypatch.setattr(
        relationship_svc_module.RelationshipService, "extract_for_workspace", fake_extract
    )
    return fetched


async def _setup(db_session, owner):
    workspace = Workspace(owner_user_id=owner, name="Test")
    db_session.add(workspace)
    await db_session.commit()
    await db_session.refresh(workspace)
    connector = await ConnectorRepository(db_session).create(
        workspace_id=workspace.id,
        source_system=SourceSystem.github,
        raw_access_token="fake-token",
        external_resource_ref="acme/widgets",
    )
    job = await IngestionService(db_session).trigger(workspace.id, connector.id)
    return workspace, connector, job


@pytest.mark.asyncio
async def test_no_active_job_returns_none(db_session, fakes):
    workspace = Workspace(owner_user_id="work-idle", name="Test")
    db_session.add(workspace)
    await db_session.commit()
    job, remaining = await IngestionService(db_session).work(workspace.id)
    assert job is None and remaining is None


@pytest.mark.asyncio
async def test_first_step_fetches_without_embedding_then_later_steps_finish(db_session, fakes):
    workspace, connector, _ = await _setup(db_session, "work-happy")
    svc = IngestionService(db_session)

    job, remaining = await svc.work(workspace.id)
    assert job.status == JobStatus.running
    assert job.fetched_at is not None
    assert remaining is None
    artifacts = ArtifactRepository(db_session)
    assert await artifacts.count_unembedded(workspace.id, SourceSystem.github) == 5

    job, remaining = await svc.work(workspace.id)
    assert remaining == 0
    assert job.status == JobStatus.complete
    assert fakes["calls"] == 1

    refreshed = await ConnectorRepository(db_session).get_by_id(workspace.id, connector.id)
    assert refreshed.status == ConnectorStatus.complete
    assert refreshed.last_ingested_at is not None


@pytest.mark.asyncio
async def test_rate_limit_stops_the_step_and_a_later_step_resumes(db_session, fakes):
    workspace, _, _ = await _setup(db_session, "work-ratelimit")
    svc = IngestionService(db_session)
    await svc.work(workspace.id)

    FakeVoyage.rate_limited = True
    job, remaining = await svc.work(workspace.id)
    assert job.status == JobStatus.running
    assert remaining == 5

    FakeVoyage.rate_limited = False
    job, remaining = await svc.work(workspace.id)
    assert remaining == 0
    assert job.status == JobStatus.complete


@pytest.mark.asyncio
async def test_fetch_that_died_mid_step_is_retried(db_session, fakes):
    workspace, _, job = await _setup(db_session, "work-stale")
    jobs = JobRepository(db_session)
    await jobs.claim(job)
    job.started_at = datetime.now(UTC) - timedelta(minutes=10)
    await db_session.commit()

    job, _ = await IngestionService(db_session).work(workspace.id)
    assert job.status == JobStatus.queued


@pytest.mark.asyncio
async def test_auth_failure_marks_connector_needs_reconnect(db_session, fakes, monkeypatch):
    workspace, connector, _ = await _setup(db_session, "work-auth")
    workspace_id, connector_id = workspace.id, connector.id

    async def auth_fail(self, connector, raw_token):
        raise ConnectorAuthError("GitHub rejected the token (HTTP 401)")

    monkeypatch.setattr(connector_svc_module.ConnectorService, "_fetch_normalized", auth_fail)
    job, _ = await IngestionService(db_session).work(workspace_id)
    assert job.status == JobStatus.failed
    refreshed = await ConnectorRepository(db_session).get_by_id(workspace_id, connector_id)
    assert refreshed.status == ConnectorStatus.needs_reconnect


@pytest.mark.asyncio
async def test_work_endpoint_drives_ingestion(client, make_jwt, db_session, fakes):
    owner = f"work-endpoint-{uuid.uuid4()}"
    token = make_jwt(owner)
    headers = {"Authorization": f"Bearer {token}"}
    resp = await client.post("/ingest/work", headers=headers)
    assert resp.status_code == 404

    workspace = Workspace(owner_user_id=owner, name="Test")
    db_session.add(workspace)
    await db_session.commit()
    resp = await client.post("/ingest/work", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"job_id": None, "status": "idle", "remaining_to_embed": None}

    connector = await ConnectorRepository(db_session).create(
        workspace_id=workspace.id,
        source_system=SourceSystem.github,
        raw_access_token="fake-token",
        external_resource_ref="acme/widgets",
    )
    await JobRepository(db_session).enqueue(workspace.id, connector.id, JobType.ingest_github)
    resp = await client.post("/ingest/work", headers=headers)
    assert resp.json()["status"] == "running"
    resp = await client.post("/ingest/work", headers=headers)
    assert resp.json() == {
        "job_id": resp.json()["job_id"],
        "status": "complete",
        "remaining_to_embed": 0,
    }


@pytest.mark.asyncio
async def test_two_overlapping_requests_fetch_only_once(db_session, fakes):
    workspace, _, job = await _setup(db_session, f"work-race-{uuid.uuid4()}")

    async with async_session_factory() as first, async_session_factory() as second:
        first_job = await JobRepository(first).get_active(workspace.id)
        second_job = await JobRepository(second).get_active(workspace.id)
        assert first_job.status == second_job.status == JobStatus.queued

        first_won = await JobRepository(first).claim(first_job)
        second_won = await JobRepository(second).claim(second_job)

    assert (first_won, second_won) == (True, False)
    await db_session.refresh(job)
    assert job.attempts == 1


async def _run_to_completion(svc, workspace_id):
    for _ in range(5):
        job, remaining = await svc.work(workspace_id)
        if job is None or job.status == JobStatus.complete:
            return job
    raise AssertionError("ingestion did not finish")


@pytest.mark.asyncio
async def test_second_step_wise_sync_creates_no_duplicates_and_embeds_nothing_new(
    db_session, fakes, monkeypatch
):
    workspace, connector, _ = await _setup(db_session, f"work-resync-{uuid.uuid4()}")
    svc = IngestionService(db_session)
    await _run_to_completion(svc, workspace.id)

    embedded_texts = []
    original = FakeVoyage.embed_batch_once

    def counting(self, batch):
        embedded_texts.extend(batch)
        return original(self, batch)

    monkeypatch.setattr(FakeVoyage, "embed_batch_once", counting)
    await svc.trigger(workspace.id, connector.id)
    job = await _run_to_completion(svc, workspace.id)

    assert job.status == JobStatus.complete
    assert embedded_texts == []
    artifacts = ArtifactRepository(db_session)
    assert await artifacts.count_unembedded(workspace.id, SourceSystem.github) == 0
    stored = await artifacts.existing_pieces(workspace.id, SourceSystem.github)
    assert len(stored) == 5


@pytest.mark.asyncio
async def test_transient_failure_waits_and_retries_instead_of_failing(
    db_session, fakes, monkeypatch
):
    workspace, connector, job = await _setup(db_session, f"work-retry-{uuid.uuid4()}")
    workspace_id, connector_id = workspace.id, connector.id

    async def flaky_fetch(self, connector, raw_token):
        raise RuntimeError("GitHub 502")

    monkeypatch.setattr(connector_svc_module.ConnectorService, "_fetch_normalized", flaky_fetch)
    svc = IngestionService(db_session)
    job, _ = await svc.work(workspace_id)

    assert job.status == JobStatus.queued
    assert job.next_attempt_at is not None
    refreshed = await ConnectorRepository(db_session).get_by_id(workspace_id, connector_id)
    assert refreshed.status == ConnectorStatus.ingesting
    assert refreshed.error_message == "GitHub 502"

    fetch_calls_before = fakes["calls"]
    job, _ = await svc.work(workspace_id)
    assert job.status == JobStatus.queued
    assert fakes["calls"] == fetch_calls_before
