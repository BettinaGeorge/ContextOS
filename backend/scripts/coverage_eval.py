"""Compares the latest coverage run of each labeled spec with the hand labels in
specs/004-spec-coverage-map/eval-labels.md, and checks SC-002 (no uncited done/partial).

    export DATABASE_URL=postgresql+asyncpg://localhost:5433/<db>
    uv run python -m scripts.coverage_eval --workspace-id <uuid>

Read-only: it never starts a run or calls a model."""

import argparse
import asyncio
import re
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

LABELS_PATH = Path(__file__).resolve().parents[2] / "specs/004-spec-coverage-map/eval-labels.md"
_ROW_RE = re.compile(r"^\|\s*(\d{3})\s*\|\s*([A-Z]+-\d+)\s*\|\s*(\w+)\s*\|")
_SPEC_RE = re.compile(r"(?:^|/)specs/(\d{3})-")


def parse_labels(text: str) -> dict[tuple[str, str], str]:
    """{(spec number, requirement key): label} from the markdown table rows."""
    labels = {}
    for line in text.splitlines():
        match = _ROW_RE.match(line)
        if match:
            labels[(match.group(1), match.group(2))] = match.group(3)
    return labels


@dataclass
class Prediction:
    status: str
    cited: bool


@dataclass
class Score:
    agree: int = 0
    total: int = 0
    unlabeled: int = 0
    uncited_positive: list[str] = field(default_factory=list)
    confusion: Counter = field(default_factory=Counter)

    @property
    def rate(self) -> float:
        return self.agree / self.total if self.total else 0.0


def score(
    labels: dict[tuple[str, str], str], predictions: dict[tuple[str, str], Prediction]
) -> Score:
    result = Score()
    for key, prediction in predictions.items():
        if prediction.status in ("done", "partial") and not prediction.cited:
            result.uncited_positive.append(f"{key[0]} {key[1]}")
        label = labels.get(key)
        if label is None:
            result.unlabeled += 1
            continue
        result.total += 1
        result.agree += int(label == prediction.status)
        result.confusion[(label, prediction.status)] += 1
    return result


async def _load_predictions(workspace_id: uuid.UUID) -> dict[tuple[str, str], Prediction]:
    from src.core.db import async_session_factory
    from src.repositories.coverage_repository import CoverageRepository

    predictions = {}
    async with async_session_factory() as session:
        repo = CoverageRepository(session)
        for spec_ref, run in (await repo.latest_runs(workspace_id)).items():
            match = _SPEC_RE.search(spec_ref)
            if match is None:
                continue
            for row in await repo.requirements(workspace_id, run.id):
                cited = any(item.get("cited") for item in row.evidence)
                predictions[(match.group(1), row.req_key)] = Prediction(row.status, cited)
    return predictions


def report(result: Score, per_spec: dict[str, Score]) -> str:
    lines = [f"spec {s}: {r.agree}/{r.total} agree ({r.rate:.0%})" for s, r in per_spec.items()]
    lines.append(
        f"overall: {result.agree}/{result.total} agree ({result.rate:.0%}); SC-001 target 80%"
    )
    lines.append(f"SC-002 uncited done/partial: {len(result.uncited_positive)} (target 0)")
    lines.append("disagreements (label -> predicted):")
    for (label, predicted), count in sorted(result.confusion.items()):
        if label != predicted:
            lines.append(f"  {label} -> {predicted}: {count}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--workspace-id", type=uuid.UUID, required=True)
    args = parser.parse_args()
    labels = parse_labels(LABELS_PATH.read_text())
    predictions = asyncio.run(_load_predictions(args.workspace_id))
    per_spec = {
        spec: score(labels, {k: v for k, v in predictions.items() if k[0] == spec})
        for spec in sorted({k[0] for k in predictions})
    }
    print(report(score(labels, predictions), per_spec))


if __name__ == "__main__":
    main()
