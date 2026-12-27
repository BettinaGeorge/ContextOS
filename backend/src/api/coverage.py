from collections import Counter
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.errors import DomainError, NotFoundError
from src.core.auth import CurrentUser, get_current_user
from src.core.db import get_db
from src.models.coverage import CoverageRun, CoverageStatus, RequirementCoverage
from src.repositories.workspace_repository import WorkspaceRepository
from src.services.coverage_svc import (
    CoverageService,
    ModelUnavailableError,
    NoRequirementsError,
    SpecNotFoundError,
)

router = APIRouter(prefix="/coverage", tags=["coverage"])


class EvidenceResponse(BaseModel):
    artifact_id: str
    title: str
    source_url: str
    artifact_type: str
    origin: str
    why: str
    cited: bool = False


class TaskClaimResponse(BaseModel):
    task_id: str
    done: bool


class ChangedResponse(BaseModel):
    artifact_id: str
    title: str
    source_url: str
    removed: bool


class DriftResponse(BaseModel):
    kind: str
    detail: str
    changed: list[ChangedResponse] = []


class NewRequirementResponse(BaseModel):
    key: str
    text: str
    line: int


class RequirementResponse(BaseModel):
    key: str
    text: str
    line: int
    status: str
    reason: str | None
    evidence: list[EvidenceResponse]
    task_claims: list[TaskClaimResponse]
    drift: DriftResponse | None = None


class RunResponse(BaseModel):
    run_id: str
    spec_ref: str
    spec_title: str
    spec_url: str
    status: str
    created_at: str
    total: int
    judged: int
    counts: dict[str, int]
    vector_search: bool
    requirements: list[RequirementResponse]
    drifted: int = 0
    new_in_spec: list[NewRequirementResponse] = []


class RunSummary(BaseModel):
    run_id: str
    status: str
    created_at: str


class SpecResponse(BaseModel):
    spec_ref: str
    title: str
    source_url: str
    kind: str
    latest_run: RunSummary | None


class StartRunRequest(BaseModel):
    spec_ref: str


def get_coverage_service(db: AsyncSession = Depends(get_db)) -> CoverageService:
    """A dependency so tests can swap in fake Groq/Voyage clients."""
    return CoverageService(db)


async def _workspace_id(db: AsyncSession, user: CurrentUser) -> UUID:
    workspace = await WorkspaceRepository(db).get_by_owner(user.user_id)
    if workspace is None:
        raise NotFoundError(error="workspace_not_found")
    return workspace.id


async def _respond(
    service: CoverageService,
    workspace_id: UUID,
    run: CoverageRun,
    rows: list[RequirementCoverage],
) -> RunResponse:
    """Every run response carries drift against the workspace as it is now (specs/005)."""
    drift, added = await service.drift(workspace_id, rows, run.spec_ref)
    response = _to_run(run, rows)
    for requirement in response.requirements:
        found = drift.get(requirement.key)
        if found is not None:
            requirement.drift = DriftResponse(
                kind=found.kind,
                detail=found.detail,
                changed=[ChangedResponse(**vars(c)) for c in found.changed],
            )
    response.drifted = sum(1 for r in response.requirements if r.drift is not None)
    response.new_in_spec = [
        NewRequirementResponse(key=r.key, text=r.text, line=r.line) for r in added
    ]
    return response


def _to_run(run: CoverageRun, rows: list[RequirementCoverage]) -> RunResponse:
    counts = Counter(r.status for r in rows)
    return RunResponse(
        run_id=str(run.id),
        spec_ref=run.spec_ref,
        spec_title=run.spec_title,
        spec_url=run.spec_url,
        status=run.status,
        created_at=run.created_at.isoformat(),
        total=len(rows),
        judged=len(rows) - counts[CoverageStatus.pending],
        counts={s.value: counts[s] for s in CoverageStatus if s != CoverageStatus.pending},
        vector_search=run.vector_search,
        requirements=[
            RequirementResponse(
                key=r.req_key,
                text=r.text,
                line=r.line,
                status=r.status,
                reason=r.reason,
                evidence=[
                    EvidenceResponse(**{k: v for k, v in e.items() if k != "checksum"})
                    for e in r.evidence
                ],
                task_claims=[TaskClaimResponse(**c) for c in r.task_claims],
            )
            for r in rows
        ],
    )


@router.get("/specs", response_model=list[SpecResponse])
async def list_specs(
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: CoverageService = Depends(get_coverage_service),
) -> list[SpecResponse]:
    workspace_id = await _workspace_id(db, user)
    return [
        SpecResponse(
            spec_ref=s.spec_ref,
            title=s.title,
            source_url=s.source_url,
            kind=s.kind,
            latest_run=RunSummary(
                run_id=str(s.latest_run.id),
                status=s.latest_run.status,
                created_at=s.latest_run.created_at.isoformat(),
            )
            if s.latest_run
            else None,
        )
        for s in await service.list_specs(workspace_id)
    ]


@router.post("/runs", response_model=RunResponse, status_code=201)
async def start_run(
    body: StartRunRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: CoverageService = Depends(get_coverage_service),
) -> RunResponse:
    workspace_id = await _workspace_id(db, user)
    try:
        run = await service.start_run(workspace_id, body.spec_ref)
    except SpecNotFoundError as exc:
        raise NotFoundError(error="spec_not_found", detail=body.spec_ref) from exc
    except NoRequirementsError as exc:
        raise DomainError(
            error="no_requirements",
            detail="No requirement lines (FR-001, REQ-1, or MUST/SHALL bullets) were found.",
            status_code=422,
        ) from exc
    result = await service.get_run(workspace_id, run.id)
    return await _respond(service, workspace_id, *result)


@router.get("/runs/{run_id}", response_model=RunResponse)
async def get_run(
    run_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: CoverageService = Depends(get_coverage_service),
) -> RunResponse:
    workspace_id = await _workspace_id(db, user)
    result = await service.get_run(workspace_id, run_id)
    if result is None:
        raise NotFoundError(error="run_not_found")
    return await _respond(service, workspace_id, *result)


@router.post("/runs/{run_id}/work", response_model=RunResponse)
async def work_run(
    run_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: CoverageService = Depends(get_coverage_service),
) -> RunResponse:
    workspace_id = await _workspace_id(db, user)
    try:
        result = await service.work(workspace_id, run_id)
    except ModelUnavailableError as exc:
        raise DomainError(
            error="model_unavailable",
            detail="The AI provider refused the request (check the API key and model). "
            "No requirement was marked; the run can continue once it is fixed.",
            status_code=503,
        ) from exc
    if result is None:
        raise NotFoundError(error="run_not_found")
    return await _respond(service, workspace_id, *result)
