from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.main import app
from tests.conftest import make_client


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_everything_is_under_api(session_factory: sessionmaker[Session]) -> None:
    # The `client` fixture adds /api for us; this one uses full paths.
    raw = make_client(app, session_factory)

    assert raw.get("/api/health").status_code == 200
    assert raw.get("/api/openapi.json").status_code == 200
    assert raw.get("/health").status_code == 404
    assert raw.get("/openapi.json").status_code == 404
    paths = raw.get("/api/openapi.json").json()["paths"]
    assert paths and all(path.startswith("/api/") for path in paths)
