import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.database import Base, get_db, normalize_database_url
from backend.db import models  # noqa: F401
from backend.main import app


@pytest.fixture()
def client() -> TestClient:
    """Provide a TestClient backed by a fresh isolated in-memory SQLite database."""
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


def test_normalize_database_url() -> None:
    assert (
        normalize_database_url("postgres://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )


def test_machine_crud_and_safe_retire(client: TestClient) -> None:
    # Create machine
    res = client.post(
        "/api/v1/machines",
        json={
            "machine_code": "cnc-001",
            "name": "CNC Lathe #1",
            "machine_type": "CNC Lathe",
            "location": "Bay A",
            "total_operating_hours": 120.5,
        },
    )
    assert res.status_code == 201
    machine = res.json()
    assert machine["machine_code"] == "CNC-001"
    assert machine["hours_since_last_maintenance"] == 120.5
    assert machine["status"] == "active"
    assert machine["is_active"] is True
    machine_id = machine["id"]

    # Duplicate machine code -> 409 Conflict
    dup = client.post(
        "/api/v1/machines",
        json={
            "machine_code": "CNC-001",
            "name": "Duplicate",
            "machine_type": "CNC Lathe",
        },
    )
    assert dup.status_code == 409

    # Invalid negative hours -> 422 Unprocessable Entity
    bad = client.post(
        "/api/v1/machines",
        json={
            "machine_code": "CNC-002",
            "name": "Bad Hours",
            "machine_type": "Lathe",
            "total_operating_hours": -5,
        },
    )
    assert bad.status_code == 422

    # List & search
    listed = client.get("/api/v1/machines", params={"search": "Lathe"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # Get individual
    single = client.get(f"/api/v1/machines/{machine_id}")
    assert single.status_code == 200
    assert single.json()["name"] == "CNC Lathe #1"

    # Missing machine -> 404
    missing = client.get("/api/v1/machines/9999")
    assert missing.status_code == 404

    # Update operating hours -> increments hours_since_last_maintenance
    updated = client.patch(
        f"/api/v1/machines/{machine_id}",
        json={"location": "Bay B", "total_operating_hours": 145.5},
    )
    assert updated.status_code == 200
    assert updated.json()["location"] == "Bay B"
    assert updated.json()["hours_since_last_maintenance"] == 145.5

    # Safely retire machine
    retired = client.delete(f"/api/v1/machines/{machine_id}")
    assert retired.status_code == 200
    assert retired.json()["status"] == "retired"
    assert retired.json()["is_active"] is False

    # Excluded by default, visible when include_retired=true
    assert len(client.get("/api/v1/machines").json()) == 0
    assert len(client.get("/api/v1/machines", params={"include_retired": True}).json()) == 1


def test_technicians_crud_and_validation(client: TestClient) -> None:
    res = client.post(
        "/api/v1/technicians",
        json={
            "name": "Riya Sharma",
            "specialty": "Hydraulics",
            "email": "Riya@Workshop.local",
            "is_available": True,
            "shift_window": "09:00-17:00",
        },
    )
    assert res.status_code == 201
    assert res.json()["email"] == "riya@workshop.local"

    # Add unavailable technician
    res2 = client.post(
        "/api/v1/technicians",
        json={
            "name": "Arjun Mehta",
            "specialty": "Electrical",
            "email": "arjun@workshop.local",
            "is_available": False,
        },
    )
    assert res2.status_code == 201

    # Duplicate email -> 409
    dup = client.post(
        "/api/v1/technicians",
        json={
            "name": "Duplicate",
            "specialty": "General",
            "email": "riya@workshop.local",
        },
    )
    assert dup.status_code == 409

    # Invalid email -> 422
    bad_email = client.post(
        "/api/v1/technicians",
        json={
            "name": "Invalid",
            "specialty": "General",
            "email": "not-an-email",
        },
    )
    assert bad_email.status_code == 422

    # List all vs available_only
    assert len(client.get("/api/v1/technicians").json()) == 2
    avail = client.get("/api/v1/technicians", params={"available_only": True}).json()
    assert len(avail) == 1
    assert avail[0]["name"] == "Riya Sharma"


def test_maintenance_history_updates_machine_features(client: TestClient) -> None:
    machine = client.post(
        "/api/v1/machines",
        json={
            "machine_code": "PRESS-01",
            "name": "Hydraulic Press #1",
            "machine_type": "Hydraulic Press",
            "total_operating_hours": 300.0,
        },
    ).json()
    tech = client.post(
        "/api/v1/technicians",
        json={
            "name": "Karan Patel",
            "specialty": "Hydraulics",
            "email": "karan@workshop.local",
        },
    ).json()

    # Non-existent machine -> 404
    bad_machine = client.post(
        "/api/v1/maintenance",
        json={
            "machine_id": 999,
            "fault_type": "Oil Leak",
            "action_taken": "Attempted seal replacement.",
        },
    )
    assert bad_machine.status_code == 404

    # Non-existent technician -> 404
    bad_tech = client.post(
        "/api/v1/maintenance",
        json={
            "machine_id": machine["id"],
            "technician_id": 999,
            "fault_type": "Oil Leak",
            "action_taken": "Attempted seal replacement.",
        },
    )
    assert bad_tech.status_code == 404

    # Valid maintenance event
    maint = client.post(
        "/api/v1/maintenance",
        json={
            "machine_id": machine["id"],
            "technician_id": tech["id"],
            "fault_type": "Bearing Wear",
            "action_taken": "Replaced main bearing and re-calibrated alignment.",
            "downtime_hours": 2.5,
            "cost": 450.0,
        },
    )
    assert maint.status_code == 201
    record = maint.json()
    assert record["machine_id"] == machine["id"]
    assert record["technician_id"] == tech["id"]

    # Confirm machine maintenance-derived features updated
    refreshed = client.get(f"/api/v1/machines/{machine['id']}").json()
    assert refreshed["maintenance_count"] == 1
    assert refreshed["hours_since_last_maintenance"] == 0.0
    assert refreshed["last_maintenance_at"] is not None

    # Confirm history list works and filters by machine_id
    history = client.get("/api/v1/maintenance", params={"machine_id": machine["id"]})
    assert history.status_code == 200
    assert len(history.json()) == 1

    # Retiring machine preserves maintenance history
    client.delete(f"/api/v1/machines/{machine['id']}")
    assert len(client.get("/api/v1/maintenance", params={"machine_id": machine["id"]}).json()) == 1
