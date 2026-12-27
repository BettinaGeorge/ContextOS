import pytest


@pytest.mark.skip(reason="scratch: a skipped test must fail CI")
def test_skipped_to_prove_ci_rejects_skips():
    pass
