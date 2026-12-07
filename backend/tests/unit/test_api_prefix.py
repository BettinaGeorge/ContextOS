from fastapi.testclient import TestClient

from src.main import app


def test_health_reachable_with_and_without_vercel_api_prefix():
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/health").json() == {"status": "ok"}


def test_paths_that_only_start_with_api_letters_are_untouched():
    client = TestClient(app)
    assert client.get("/apihealth").status_code == 404
