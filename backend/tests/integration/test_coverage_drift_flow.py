"""specs/005 SC-001/SC-002: after a cited file and a requirement line change, reading the run
flags exactly those requirements, lists the new one, and makes no model calls."""

import uuid

import pytest
from sqlalchemy import select

from src.api.coverage import get_coverage_service
from src.main import app
from src.models.artifact import EMBEDDING_DIM, Artifact, ArtifactType, SourceSystem
from src.models.workspace import Workspace
from src.services.coverage_svc import CoverageService

SPEC_PATH = "specs/008-drift/spec.md"
SPEC = """# Feature Specification: Drift demo

- **FR-001**: System MUST retry failed ingestion jobs with backoff.
- **FR-002**: System MUST export coverage reports as spreadsheets.
"""


class FakeVoyage:
    def embed_queries_once(self, texts):
        return [[0.1] * EMBEDDING_DIM for _ in texts]


class CitingGroq:
    def __init__(self):
        self.calls = 0

    def judge_requirement(self, key, text, evidence, model=None):
        self.calls += 1
        return f"STATUS: done\nREASON: Implemented [cite:{evidence[0].artifact_id}]."


def file(ws, path, content):
    return Artifact(
        workspace_id=ws.id, source_system=SourceSystem.github,
        artifact_type=ArtifactType.source_file, source_artifact_id=path, title=path,
        content=content, checksum=f"sum-{content}",
        source_url=f"https://github.com/acme/w/blob/HEAD/{path}",
    )  # fmt: skip


@pytest.mark.asyncio
async def test_drift_flags_exactly_what_changed(client, db_session, make_jwt):
    user = f"drift-{uuid.uuid4()}"
    ws = Workspace(owner_user_id=user, name="Drift")
    db_session.add(ws)
    await db_session.commit()
    await db_session.refresh(ws)
    db_session.add_all(
        [
            file(ws, SPEC_PATH, SPEC),
            file(ws, "src/jobs.py", "def retry_failed_ingestion_jobs(): backoff()"),
            file(ws, "src/reports.py", "def export_coverage_reports_spreadsheets(): pass"),
        ]
    )
    await db_session.commit()
    groq = CitingGroq()
    app.dependency_overrides[get_coverage_service] = lambda: CoverageService(
        db_session, FakeVoyage(), groq
    )
    headers = {"Authorization": f"Bearer {make_jwt(user)}"}
    try:
        run = (
            await client.post("/coverage/runs", json={"spec_ref": SPEC_PATH}, headers=headers)
        ).json()
        run = (await client.post(f"/coverage/runs/{run['run_id']}/work", headers=headers)).json()
        assert run["status"] == "complete" and run["drifted"] == 0
        cited_fr1 = next(e for e in run["requirements"][0]["evidence"] if e["cited"])

        # The cited file for FR-001 changes; FR-002's text changes; FR-003 is added.
        jobs = await db_session.get(Artifact, uuid.UUID(cited_fr1["artifact_id"]))
        jobs.content, jobs.checksum = "def retry(): pass", "sum-new"
        spec = (
            await db_session.execute(
                select(Artifact).where(
                    Artifact.workspace_id == ws.id, Artifact.source_artifact_id == SPEC_PATH
                )
            )
        ).scalar_one()
        spec.content = SPEC.replace("as spreadsheets", "as CSV files") + (
            "- **FR-003**: System MUST email a weekly summary.\n"
        )
        await db_session.commit()

        calls = groq.calls
        after = (await client.get(f"/coverage/runs/{run['run_id']}", headers=headers)).json()
        assert groq.calls == calls  # SC-002: no model calls
        drift = {r["key"]: r["drift"] for r in after["requirements"]}
        assert drift["FR-001"]["kind"] == "code_changed"
        assert drift["FR-001"]["changed"][0]["title"] == cited_fr1["title"]
        assert drift["FR-002"]["kind"] == "spec_changed"
        assert after["drifted"] == 2
        assert [n["key"] for n in after["new_in_spec"]] == ["FR-003"]
        assert all("checksum" not in e for r in after["requirements"] for e in r["evidence"])
    finally:
        app.dependency_overrides.pop(get_coverage_service, None)
