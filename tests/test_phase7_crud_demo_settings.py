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


def test_user_profile_update_and_delete(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": "First Name", "email": "owner@workshop.com", "password": "Password123"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    upd = client.patch("/api/v1/auth/me", headers=headers, json={"full_name": "Updated Name"})
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Updated Name"

    deleted = client.delete("/api/v1/auth/me", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "deleted"

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_demo_seed_edit_and_reset_flow(client: TestClient) -> None:
    seeded = client.post("/api/v1/demo/seed")
    assert seeded.status_code == 200
    assert seeded.json()["status"] == "seeded"

    # Idempotent re-seed adds nothing duplicated
    reseed = client.post("/api/v1/demo/seed")
    assert reseed.status_code == 200
    assert sum(reseed.json()["added"].values()) == 0

    # Verify populated pages
    assert len(client.get("/api/v1/machines").json()) >= 4
    techs = client.get("/api/v1/technicians").json()
    assert len(techs) >= 4
    maint = client.get("/api/v1/maintenance").json()
    assert len(maint) >= 5
    assert len(client.get("/api/v1/inspections").json()) >= 3
    assert len(client.get("/api/v1/alerts").json()) >= 4

    # Edit technician availability
    t_upd = client.patch(f"/api/v1/technicians/{techs[0]['id']}", json={"is_available": False})
    assert t_upd.status_code == 200
    assert t_upd.json()["is_available"] is False

    # Edit & delete maintenance record
    m_upd = client.patch(
        f"/api/v1/maintenance/{maint[0]['id']}",
        json={"fault_type": "Updated Fault", "cost": 999.0},
    )
    assert m_upd.status_code == 200
    assert m_upd.json()["cost"] == 999.0
    assert client.delete(f"/api/v1/maintenance/{maint[0]['id']}").status_code == 200

    # Reset settings to defaults
    client.patch("/api/v1/settings", json={"warning_prob_threshold": 0.25, "critical_prob_threshold": 0.85})
    reset_cfg = client.post("/api/v1/settings/reset")
    assert reset_cfg.status_code == 200
    assert reset_cfg.json()["warning_prob_threshold"] == 0.35
    assert reset_cfg.json()["critical_prob_threshold"] == 0.70

    # Reset operational data keeps machines intact
    reset_data = client.post("/api/v1/demo/reset")
    assert reset_data.status_code == 200
    assert len(client.get("/api/v1/alerts").json()) == 0
    assert len(client.get("/api/v1/maintenance").json()) == 0
    assert len(client.get("/api/v1/machines").json()) >= 4
