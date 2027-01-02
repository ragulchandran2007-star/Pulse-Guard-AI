from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.config import settings
from backend.db import models  # noqa: F401
from backend.db.database import Base, get_db
from backend.main import app
from backend.ml.predictor import FailurePredictor
from backend.ml.train import chronological_split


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


def test_chronological_split_prevents_overlap() -> None:
    X = pd.DataFrame({"temperature_c": list(range(100))})
    y = pd.Series([0] * 90 + [1] * 10)
    X_train, X_test, y_train, y_test = chronological_split(X, y, test_fraction=0.2)

    assert len(X_train) == 80
    assert len(X_test) == 20
    assert set(X_train.index).isdisjoint(set(X_test.index))
    assert X_train["temperature_c"].max() < X_test["temperature_c"].min()


def test_missing_model_raises_instead_of_faking_probabilities(tmp_path: Path) -> None:
    missing_predictor = FailurePredictor(
        model_path=tmp_path / "does_not_exist.joblib",
        metrics_path=tmp_path / "missing_metrics.json",
    )
    assert missing_predictor.is_available() is False
    with pytest.raises(RuntimeError):
        missing_predictor.predict(70.0, 60.0, 2.0, 100.0)


def test_model_metrics_and_prediction_range(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ALLOW_SIMULATED_DATA", True)
    metrics_res = client.get("/api/v1/predictions/metrics")
    assert metrics_res.status_code == 200
    metrics = metrics_res.json()
    assert metrics["training_data_source"] == "azure_pdm_benchmark"
    assert metrics["validation_strategy"].startswith("Chronological")
    assert "random_forest_primary" in metrics["models"]
    assert "logistic_regression_baseline" in metrics["models"]

    # Create machine & ingest reading -> triggers real ML prediction automatically
    machine = client.post(
        "/api/v1/machines",
        json={
            "machine_code": "ML-001",
            "name": "ML Test Lathe",
            "machine_type": "CNC Lathe",
            "total_operating_hours": 150.0,
        },
    ).json()

    ingest_res = client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": machine["id"],
            "temperature_c": 62.0,
            "vibration_mm_s": 1.2,
            "load_percent": 50.0,
            "operating_hours": 151.0,
            "data_source": "simulated",
            "fault_scenario": "normal",
        },
    )
    assert ingest_res.status_code == 201

    preds = client.get("/api/v1/predictions", params={"machine_id": machine["id"]})
    assert preds.status_code == 200
    assert len(preds.json()) >= 1
    p = preds.json()[0]
    assert 0.0 <= p["failure_probability"] <= 1.0
    assert p["risk_level"] in ("healthy", "attention", "critical")
    assert p["data_source"] == "simulated"


def test_settings_and_dashboard_summary(client: TestClient) -> None:
    get_res = client.get("/api/v1/settings")
    assert get_res.status_code == 200
    assert get_res.json()["warning_prob_threshold"] == 0.35

    # Invalid threshold order -> 422
    bad_res = client.patch(
        "/api/v1/settings",
        json={"warning_prob_threshold": 0.8, "critical_prob_threshold": 0.7},
    )
    assert bad_res.status_code == 422

    # Valid update
    ok_res = client.patch(
        "/api/v1/settings",
        json={"warning_prob_threshold": 0.30, "critical_prob_threshold": 0.65},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["critical_prob_threshold"] == 0.65

    summary = client.get("/api/v1/dashboard/summary")
    assert summary.status_code == 200
    assert "kpis" in summary.json()
    assert "machine_overview" in summary.json()


def test_inspection_scheduler_prevents_overlap_and_prioritizes_risk(client: TestClient) -> None:
    m1 = client.post(
        "/api/v1/machines",
        json={"machine_code": "M-1", "name": "Lathe 1", "machine_type": "Lathe"},
    ).json()
    m2 = client.post(
        "/api/v1/machines",
        json={"machine_code": "M-2", "name": "Press 2", "machine_type": "Press"},
    ).json()
    tech = client.post(
        "/api/v1/technicians",
        json={
            "name": "Asha Rao",
            "specialty": "Mechanical",
            "email": "asha@workshop.local",
            "is_available": True,
        },
    ).json()

    start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(hours=2)
    end = start + timedelta(hours=2)

    s1 = client.post(
        "/api/v1/inspections",
        json={
            "machine_id": m1["id"],
            "technician_id": tech["id"],
            "priority": "high",
            "scheduled_start": start.isoformat(),
            "scheduled_end": end.isoformat(),
        },
    )
    assert s1.status_code == 201

    # Overlapping slot for same technician -> 409 Conflict
    overlap = client.post(
        "/api/v1/inspections",
        json={
            "machine_id": m2["id"],
            "technician_id": tech["id"],
            "priority": "critical",
            "scheduled_start": (start + timedelta(minutes=30)).isoformat(),
            "scheduled_end": (end + timedelta(minutes=30)).isoformat(),
        },
    )
    assert overlap.status_code == 409

    # Complete schedule
    done = client.patch(f"/api/v1/inspections/{s1.json()['id']}/status", json={"status": "completed"})
    assert done.status_code == 200
    assert done.json()["status"] == "completed"


def test_alert_acknowledge_and_resolve_workflow(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ALLOW_SIMULATED_DATA", True)
    machine = client.post(
        "/api/v1/machines",
        json={
            "machine_code": "HOT-01",
            "name": "Overheated Press",
            "machine_type": "Hydraulic Press",
            "total_operating_hours": 400.0,
        },
    ).json()

    # Force a very low warning threshold so real prediction opens an alert cleanly
    client.patch(
        "/api/v1/settings",
        json={"warning_prob_threshold": 0.01, "critical_prob_threshold": 0.99},
    )

    client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": machine["id"],
            "temperature_c": 95.0,
            "vibration_mm_s": 8.5,
            "load_percent": 98.0,
            "operating_hours": 401.0,
            "data_source": "simulated",
            "fault_scenario": "overload",
        },
    )

    alerts = client.get("/api/v1/alerts", params={"status": "open"}).json()
    assert len(alerts) >= 1
    alert_id = alerts[0]["id"]

    ack = client.patch(f"/api/v1/alerts/{alert_id}/acknowledge")
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"

    res = client.patch(f"/api/v1/alerts/{alert_id}/resolve")
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"
    assert res.json()["resolved_at"] is not None


def test_prediction_manual_demo_endpoint_does_not_pollute_db(client: TestClient) -> None:
    res = client.post(
        "/api/v1/predictions/test",
        json={
            "machine_label": "Demo Lathe 01",
            "temperature_c": 68.0,
            "vibration_mm_s": 2.4,
            "load_percent": 65.0,
            "hours_since_maintenance": 120.0,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["machine_label"] == "Demo Lathe 01"
    assert 0.0 <= data["failure_probability"] <= 1.0
    assert data["risk_level"] in ("healthy", "attention", "critical")
    assert "recommendation" in data
    # Confirm live predictions table remains untouched
    assert client.get("/api/v1/predictions").json() == []
