import json
from pathlib import Path

from fastapi.testclient import TestClient

from atlas_copilot import __version__
from atlas_copilot.api.main import app


def test_health_returns_service_status_and_version() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_openapi_publishes_health_contract() -> None:
    with TestClient(app) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "Atlas Copilot API"
    assert "/health" in schema["paths"]


def test_exported_openapi_matches_application_schema() -> None:
    schema_path = Path(__file__).parents[1] / "openapi.json"

    with TestClient(app) as client:
        live_schema = client.get("/openapi.json").json()

    assert json.loads(schema_path.read_text(encoding="utf-8")) == live_schema
