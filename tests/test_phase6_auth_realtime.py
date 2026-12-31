import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.config import settings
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


def test_register_login_and_me_flow(client: TestClient) -> None:
    # Unauthenticated /me -> 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # First user registers -> becomes admin
    reg1 = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Workshop Admin",
            "email": "Admin@Workshop.com",
            "password": "StrongPassword123",
        },
    )
    assert reg1.status_code == 201
    data1 = reg1.json()
    assert data1["user"]["role"] == "admin"
    assert data1["user"]["email"] == "admin@workshop.com"
    token = data1["access_token"]

    # Second user -> engineer
    reg2 = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Shift Engineer",
            "email": "eng@workshop.com",
            "password": "StrongPassword123",
        },
    )
    assert reg2.status_code == 201
    assert reg2.json()["user"]["role"] == "engineer"

    # Duplicate email -> 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Dup",
            "email": "admin@workshop.com",
            "password": "StrongPassword123",
        },
    )
    assert dup.status_code == 409

    # Wrong password -> 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@workshop.com", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Valid login + /me
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@workshop.com", "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "admin@workshop.com"

    # Invalid token -> 401
    bad_me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not.a.valid.token"},
    )
    assert bad_me.status_code == 401


def test_realtime_only_mode_blocks_simulated_data(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ALLOW_SIMULATED_DATA", False)
    machine = client.post(
        "/api/v1/machines",
        json={"machine_code": "IOT-01", "name": "Real CNC", "machine_type": "CNC"},
    ).json()

    # Simulated ingestion rejected -> 403
    sim = client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": machine["id"],
            "temperature_c": 60.0,
            "vibration_mm_s": 1.5,
            "load_percent": 50.0,
            "operating_hours": 10.0,
            "data_source": "simulated",
        },
    )
    assert sim.status_code == 403

    # Simulator start endpoint rejected -> 403
    sim_start = client.post(
        "/api/v1/simulator/start",
        json={"interval_seconds": 2, "seed": 42, "scenario": "normal"},
    )
    assert sim_start.status_code == 403

    # Real physical_iot ingestion succeeds -> 201
    iot = client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": machine["id"],
            "temperature_c": 64.2,
            "vibration_mm_s": 1.9,
            "load_percent": 72.0,
            "operating_hours": 11.0,
            "data_source": "physical_iot",
        },
    )
    assert iot.status_code == 201
    assert iot.json()["data_source"] == "physical_iot"
