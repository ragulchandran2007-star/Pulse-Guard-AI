from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_health_check_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "Workshop Machine Failure Forecaster"
    assert "version" in data
    assert "environment" in data
    assert "timestamp" in data
