"""Drift rules for the coverage map (specs/005). Drift is change since a requirement was
verified, measured against what the coverage run stored. Standard library only."""

from dataclasses import dataclass, field

from src.coverage.requirements import Requirement

DELETED = object()
POSITIVE = ("done", "partial")


@dataclass(frozen=True)
class Changed:
    artifact_id: str
    title: str
    source_url: str
    removed: bool


@dataclass(frozen=True)
class Drift:
    kind: str  # removed_from_spec | spec_changed | code_changed | code_unknown
    detail: str
    changed: tuple[Changed, ...] = field(default_factory=tuple)


def _same_text(a: str, b: str) -> bool:
    return " ".join(a.split()) == " ".join(b.split())


def requirement_drift(
    status: str,
    stored_text: str,
    current_text: str | None,
    evidence: list[dict],
    current_checksums: dict[str, object],
) -> Drift | None:
    """FR-003 to FR-006, in precedence order. current_text is None when the spec no longer
    has the key; current_checksums maps artifact id to its checksum now, or DELETED."""
    if current_text is None:
        return Drift("removed_from_spec", "This requirement is no longer in the spec.")
    if not _same_text(stored_text, current_text):
        return Drift("spec_changed", "The requirement's text changed after it was checked.")
    if status not in POSITIVE:
        return None  # nothing was verified, so nothing can go stale

    changed, unknown = [], False
    for item in evidence:
        if not item.get("cited"):
            continue
        recorded = item.get("checksum")
        if recorded is None:
            unknown = True
            continue
        now = current_checksums.get(item["artifact_id"], DELETED)
        if now is DELETED or now != recorded:
            changed.append(
                Changed(item["artifact_id"], item["title"], item["source_url"], now is DELETED)
            )
    if changed:
        noun = "item" if len(changed) == 1 else "items"
        return Drift(
            "code_changed",
            f"{len(changed)} cited {noun} changed after this was verified.",
            tuple(changed),
        )
    if unknown:
        return Drift(
            "code_unknown", "This run predates drift tracking; re-run coverage to track changes."
        )
    return None


def new_in_spec(stored_keys: set[str], current: list[Requirement]) -> list[Requirement]:
    """FR-005: requirements added to the spec after the run."""
    return [r for r in current if r.key not in stored_keys]
