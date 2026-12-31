import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db import models  # noqa: F401
from backend.db.database import Base, get_db
from backend.main import app


@pytest.fixture()
def client() -> TestClient:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)


def test_frontend_index_and_static_assets_served(client: TestClient) -> None:
    index_res = client.get("/")
    assert index_res.status_code == 200
    assert "PulseGuard" in index_res.text

    for asset in [
        "/static/css/tokens.css",
        "/static/css/layout.css",
        "/static/css/components.css",
        "/static/js/api.js",
        "/static/js/charts.js",
        "/static/js/app.js",
    ]:
        res = client.get(asset)
        assert res.status_code == 200, f"Asset failed: {asset}"


def test_reports_csv_export(client: TestClient) -> None:
    machine = client.post(
        "/api/v1/machines",
        json={"machine_code": "RPT-01", "name": "Report Lathe", "machine_type": "Lathe"},
    ).json()

    client.post(
        "/api/v1/maintenance",
        json={
            "machine_id": machine["id"],
            "fault_type": "Bearing Wear",
            "action_taken": "Replaced bearing",
            "downtime_hours": 1.5,
            "cost": 200.0,
        },
    )

    csv_res = client.get("/api/v1/reports/export", params={"report_type": "maintenance"})
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    text = csv_res.text
    assert "Machine Code,Fault Type" in text
    assert "RPT-01" in text
    assert "Bearing Wear" in text

    readings_csv = client.get("/api/v1/reports/export", params={"report_type": "readings"})
    assert readings_csv.status_code == 200
    assert "Data Source" in readings_csv.text

    preds_csv = client.get("/api/v1/reports/export", params={"report_type": "predictions"})
    assert preds_csv.status_code == 200
    assert "Failure Probability" in preds_csv.text
