"""specs/004 US1/US2 through the HTTP API: start a run, judge it in time-boxed steps that
survive rate limits, and read the stored result back without new model calls."""

import uuid

import groq
import httpx
import pytest

from src.api.coverage import get_coverage_service
from src.main import app
from src.models.artifact import EMBEDDING_DIM, Artifact, ArtifactType, SourceSystem
from src.models.workspace import Workspace
from src.services.coverage_svc import CoverageService

SPEC_PATH = "specs/007-demo/spec.md"
SPEC = """# Feature Specification: Demo

- **FR-001**: System MUST retry failed ingestion jobs with backoff.
- **FR-002**: System MUST export coverage as a spreadsheet.
- **FR-003**: System MUST export ingestion jobs quickly.
"""


class FakeVoyage:
    def embed_queries_once(self, texts):
        return [[0.1] * EMBEDDING_DIM for _ in texts]


def rate_limit() -> groq.RateLimitError:
    request = httpx.Request("POST", "https://api.groq.com")
    return groq.RateLimitError(
        "slow down", response=httpx.Response(429, request=request), body=None
    )


class FakeGroq:
    """Says done (citing the first item) for FR-001, cites an unknown id for FR-002, and
    rate-limits the first attempt at FR-003."""

    def __init__(self):
        self.calls = []
        self.limited_once = False

    def judge_requirement(self, key, text, evidence, model=None):
        self.calls.append(key)
        if key == "FR-001":
            return (
                f"STATUS: done\nREASON: Implemented with backoff [cite:{evidence[0].artifact_id}]."
            )
        if key == "FR-002":
            return "STATUS: done\nREASON: Trust me [cite:not-a-real-id]."
        if not self.limited_once:
            self.limited_once = True
            raise rate_limit()
        return "STATUS: needs_human\nREASON: Too vague to check."


class StepClock:
    """Each reading advances one second, so a 2.5 second budget allows two judgments."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        self.now += 1.0
        return self.now


@pytest.fixture
async def setup(db_session, make_jwt):
    user_id = f"coverage-{uuid.uuid4()}"
    ws = Workspace(owner_user_id=user_id, name="Coverage flow")
    db_session.add(ws)
    await db_session.commit()
    await db_session.refresh(ws)
    db_session.add_all(
        [
            Artifact(
                workspace_id=ws.id, source_system=SourceSystem.github,
                artifact_type=ArtifactType.source_file, source_artifact_id=SPEC_PATH,
                title=SPEC_PATH, content=SPEC,
                source_url=f"https://github.com/acme/w/blob/HEAD/{SPEC_PATH}",
            ),
            Artifact(
                workspace_id=ws.id, source_system=SourceSystem.github,
                artifact_type=ArtifactType.source_file, source_artifact_id="src/jobs.py",
                title="src/jobs.py", content="def retry_failed_ingestion_jobs(): backoff()",
                source_url="https://github.com/acme/w/blob/HEAD/src/jobs.py",
            ),
            Artifact(
                workspace_id=ws.id, source_system=SourceSystem.github,
                artifact_type=ArtifactType.source_file, source_artifact_id="src/export.py",
                title="src/export.py", content="def export_coverage_spreadsheet(): pass",
                source_url="https://github.com/acme/w/blob/HEAD/src/export.py",
            ),
        ]
    )  # fmt: skip
    await db_session.commit()

    fake_groq, clock = FakeGroq(), StepClock()

    def service_override():
        return _BudgetedService(db_session, FakeVoyage(), fake_groq, clock)

    app.dependency_overrides[get_coverage_service] = service_override
    yield {"headers": {"Authorization": f"Bearer {make_jwt(user_id)}"}, "groq": fake_groq}
    app.dependency_overrides.pop(get_coverage_service, None)


class _BudgetedService(CoverageService):
    async def work(self, workspace_id, run_id, budget_seconds=2.5):
        return await super().work(workspace_id, run_id, budget_seconds)


@pytest.mark.asyncio
async def test_full_flow(client, setup):
    headers, fake_groq = setup["headers"], setup["groq"]

    specs = (await client.get("/coverage/specs", headers=headers)).json()
    assert [s["spec_ref"] for s in specs] == [SPEC_PATH]
    assert specs[0]["latest_run"] is None

    started = await client.post("/coverage/runs", json={"spec_ref": SPEC_PATH}, headers=headers)
    assert started.status_code == 201
    run = started.json()
    assert (run["status"], run["total"], run["judged"]) == ("running", 3, 0)
    assert fake_groq.calls == []  # starting a run never calls the model

    run = (await client.post(f"/coverage/runs/{run['run_id']}/work", headers=headers)).json()
    assert run["judged"] == 2 and run["status"] == "running"  # budget spent after two

    run = (await client.post(f"/coverage/runs/{run['run_id']}/work", headers=headers)).json()
    assert run["judged"] == 2  # FR-003 was rate-limited: still pending, run not failed

    run = (await client.post(f"/coverage/runs/{run['run_id']}/work", headers=headers)).json()
    assert run["status"] == "complete"
    by_key = {r["key"]: r for r in run["requirements"]}
    assert by_key["FR-001"]["status"] == "done"
    assert any(e["cited"] for e in by_key["FR-001"]["evidence"])
    assert by_key["FR-002"]["status"] == "needs_human"  # cited an id it was never shown
    assert not any(e["cited"] for e in by_key["FR-002"]["evidence"])
    assert by_key["FR-003"]["status"] == "needs_human"
    assert run["counts"] == {"done": 1, "partial": 0, "missing": 0, "needs_human": 2}

    calls = len(fake_groq.calls)
    again = (await client.get(f"/coverage/runs/{run['run_id']}", headers=headers)).json()
    assert again["status"] == "complete" and len(fake_groq.calls) == calls

    specs = (await client.get("/coverage/specs", headers=headers)).json()
    assert specs[0]["latest_run"]["run_id"] == run["run_id"]


@pytest.mark.asyncio
async def test_errors_and_isolation(client, setup, make_jwt, db_session):
    headers = setup["headers"]
    missing = await client.post("/coverage/runs", json={"spec_ref": "nope.md"}, headers=headers)
    assert (missing.status_code, missing.json()["error"]) == (404, "spec_not_found")
    empty = await client.post("/coverage/runs", json={"spec_ref": "src/jobs.py"}, headers=headers)
    assert (empty.status_code, empty.json()["error"]) == (422, "no_requirements")

    run = (
        await client.post("/coverage/runs", json={"spec_ref": SPEC_PATH}, headers=headers)
    ).json()
    other_user = f"other-{uuid.uuid4()}"
    db_session.add(Workspace(owner_user_id=other_user, name="Other"))
    await db_session.commit()
    other = {"Authorization": f"Bearer {make_jwt(other_user)}"}
    assert (await client.get(f"/coverage/runs/{run['run_id']}", headers=other)).status_code == 404
    assert (
        await client.post(f"/coverage/runs/{run['run_id']}/work", headers=other)
    ).status_code == 404


class RetiredModelGroq:
    def judge_requirement(self, key, text, evidence, model=None):
        request = httpx.Request("POST", "https://api.groq.com")
        raise groq.NotFoundError(
            "model_not_found", response=httpx.Response(404, request=request), body=None
        )


@pytest.mark.asyncio
async def test_retired_model_is_reported_not_hidden(client, setup, db_session):
    headers = setup["headers"]
    app.dependency_overrides[get_coverage_service] = lambda: CoverageService(
        db_session, FakeVoyage(), RetiredModelGroq()
    )
    run = (
        await client.post("/coverage/runs", json={"spec_ref": SPEC_PATH}, headers=headers)
    ).json()
    response = await client.post(f"/coverage/runs/{run['run_id']}/work", headers=headers)
    assert (response.status_code, response.json()["error"]) == (503, "model_unavailable")
    after = (await client.get(f"/coverage/runs/{run['run_id']}", headers=headers)).json()
    assert after["judged"] == 0  # nothing was mislabeled "needs a human"
