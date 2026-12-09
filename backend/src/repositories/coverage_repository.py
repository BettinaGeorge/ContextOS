import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.coverage import CoverageRun, CoverageStatus, RequirementCoverage


class CoverageRepository:
    """Every query is scoped by workspace_id (Constitution Principle VI, specs/004 FR-013)."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def create(self, run: CoverageRun, requirements: list[RequirementCoverage]) -> None:
        self._session.add(run)
        await self._session.flush()
        for requirement in requirements:
            requirement.run_id = run.id
            requirement.workspace_id = run.workspace_id
        self._session.add_all(requirements)
        await self._session.commit()

    async def get_run(self, workspace_id: uuid.UUID, run_id: uuid.UUID) -> CoverageRun | None:
        result = await self._session.execute(
            select(CoverageRun).where(
                CoverageRun.workspace_id == workspace_id, CoverageRun.id == run_id
            )
        )
        return result.scalar_one_or_none()

    async def requirements(
        self, workspace_id: uuid.UUID, run_id: uuid.UUID
    ) -> list[RequirementCoverage]:
        result = await self._session.execute(
            select(RequirementCoverage)
            .where(
                RequirementCoverage.workspace_id == workspace_id,
                RequirementCoverage.run_id == run_id,
            )
            .order_by(RequirementCoverage.position)
        )
        return list(result.scalars().all())

    async def pending(
        self, workspace_id: uuid.UUID, run_id: uuid.UUID
    ) -> list[RequirementCoverage]:
        return [
            r
            for r in await self.requirements(workspace_id, run_id)
            if r.status == CoverageStatus.pending
        ]

    async def latest_runs(self, workspace_id: uuid.UUID) -> dict[str, CoverageRun]:
        """The newest run per spec, keyed by spec_ref."""
        result = await self._session.execute(
            select(CoverageRun)
            .where(CoverageRun.workspace_id == workspace_id)
            .order_by(CoverageRun.created_at.desc())
        )
        latest: dict[str, CoverageRun] = {}
        for run in result.scalars().all():
            latest.setdefault(run.spec_ref, run)
        return latest

    async def commit(self) -> None:
        await self._session.commit()
