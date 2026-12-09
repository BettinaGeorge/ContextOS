from scripts.coverage_eval import LABELS_PATH, Prediction, parse_labels, report, score

TABLE = """| spec | key | label | note |
|---|---|---|---|
| 001 | FR-001 | done | |
| 001 | FR-002 | missing | not built |
| 003 | FR-025 | needs_human | a MUST NOT |
"""


def test_parse_labels():
    assert parse_labels(TABLE) == {
        ("001", "FR-001"): "done",
        ("001", "FR-002"): "missing",
        ("003", "FR-025"): "needs_human",
    }


def test_score_agreement_confusion_and_uncited():
    labels = parse_labels(TABLE)
    predictions = {
        ("001", "FR-001"): Prediction("done", cited=True),
        ("001", "FR-002"): Prediction("partial", cited=False),
        ("003", "FR-025"): Prediction("needs_human", cited=False),
        ("009", "FR-001"): Prediction("missing", cited=False),
    }
    result = score(labels, predictions)
    assert (result.agree, result.total, result.unlabeled) == (2, 3, 1)
    assert result.uncited_positive == ["001 FR-002"]
    assert result.confusion[("missing", "partial")] == 1
    text = report(result, {"001": result})
    assert "overall: 2/3 agree (67%)" in text
    assert "missing -> partial: 1" in text


def test_the_real_labels_file_parses():
    labels = parse_labels(LABELS_PATH.read_text())
    assert len(labels) == 53
    assert set(labels.values()) <= {"done", "partial", "missing", "needs_human"}
