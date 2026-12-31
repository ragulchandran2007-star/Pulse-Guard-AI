import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.config import settings
from backend.db import models  # noqa: F401
from backend.db.database import Base, get_db
from backend.main import app
from simulator.sensor_simulator import SensorSimulator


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


def _create_machine(client: TestClient, code: str = "CNC-101") -> dict:
    res = client.post(
        "/api/v1/machines",
        json={
            "machine_code": code,
            "name": f"Machine {code}",
            "machine_type": "CNC Lathe",
            "total_operating_hours": 100.0,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_ingest_distinguishes_simulated_and_physical_iot(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ALLOW_SIMULATED_DATA", True)
    machine = _create_machine(client)

    sim_res = client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": machine["id"],
            "temperature_c": 61.5,
            "vibration_mm_s": 1.85,
            "load_percent": 68.0,
            "operating_hours": 102.0,
            "data_source": "simulated",
            "fault_scenario": "normal",
        },
    )
    assert sim_res.status_code == 201
    assert sim_res.json()["data_source"] == "simulated"
    assert sim_res.json()["fault_scenario"] == "normal"

    # Physical IoT reading strips fault_scenario
    iot_res = client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": machine["id"],
            "temperature_c": 63.2,
            "vibration_mm_s": 2.05,
            "load_percent": 70.0,
            "operating_hours": 105.0,
            "data_source": "physical_iot",
            "fault_scenario": "cooling_failure",
        },
    )
    assert iot_res.status_code == 201
    assert iot_res.json()["data_source"] == "physical_iot"
    assert iot_res.json()["fault_scenario"] is None

    # Operating hours and hours_since_last_maintenance updated
    refreshed = client.get(f"/api/v1/machines/{machine['id']}").json()
    assert refreshed["total_operating_hours"] == 105.0
    assert refreshed["hours_since_last_maintenance"] == 105.0

    # Filter readings by data_source
    sim_only = client.get(
        f"/api/v1/machines/{machine['id']}/readings",
        params={"data_source": "simulated"},
    ).json()
    iot_only = client.get(
        f"/api/v1/machines/{machine['id']}/readings",
        params={"data_source": "physical_iot"},
    ).json()
    assert len(sim_only) == 1
    assert len(iot_only) == 1

    # Latest endpoint returns latest reading per machine
    latest = client.get("/api/v1/sensors/latest").json()
    assert len(latest) == 1
    assert latest[0]["data_source"] == "physical_iot"


def test_ingest_validation_and_iot_api_key(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    machine = _create_machine(client)

    # Invalid data_source -> 422
    bad_source = client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": machine["id"],
            "temperature_c": 60.0,
            "vibration_mm_s": 1.5,
            "load_percent": 50.0,
            "operating_hours": 101.0,
            "data_source": "random_source",
        },
    )
    assert bad_source.status_code == 422

    # Missing machine -> 404
    missing_machine = client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": 9999,
            "temperature_c": 60.0,
            "vibration_mm_s": 1.5,
            "load_percent": 50.0,
            "operating_hours": 101.0,
            "data_source": "physical_iot",
        },
    )
    assert missing_machine.status_code == 404

    # Enforce IOT_API_KEY when configured
    monkeypatch.setattr(settings, "IOT_API_KEY", "secret-key-123")
    unauthorized = client.post(
        "/api/v1/sensors/ingest",
        json={
            "machine_id": machine["id"],
            "temperature_c": 60.0,
            "vibration_mm_s": 1.5,
            "load_percent": 50.0,
            "operating_hours": 101.0,
            "data_source": "physical_iot",
        },
    )
    assert unauthorized.status_code == 401

    authorized = client.post(
        "/api/v1/sensors/ingest",
        headers={"X-API-Key": "secret-key-123"},
        json={
            "machine_id": machine["id"],
            "temperature_c": 60.0,
            "vibration_mm_s": 1.5,
            "load_percent": 50.0,
            "operating_hours": 101.0,
            "data_source": "physical_iot",
        },
    )
    assert authorized.status_code == 201


def test_websocket_broadcasts_live_sensor_reading(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ALLOW_SIMULATED_DATA", True)
    machine = _create_machine(client, "MILL-01")

    with client.websocket_connect("/ws/live") as ws:
        res = client.post(
            "/api/v1/sensors/ingest",
            json={
                "machine_id": machine["id"],
                "temperature_c": 72.4,
                "vibration_mm_s": 3.12,
                "load_percent": 81.5,
                "operating_hours": 100.5,
                "data_source": "simulated",
                "fault_scenario": "bearing_wear",
            },
        )
        assert res.status_code == 201

        message = ws.receive_json()
        assert message["type"] == "sensor_reading"
        assert message["data"]["machine_code"] == "MILL-01"
        assert message["data"]["temperature_c"] == 72.4
        assert message["data"]["data_source"] == "simulated"
        assert message["data"]["fault_scenario"] == "bearing_wear"


def test_simulator_reproducibility_and_fault_scenarios() -> None:
    sim_a = SensorSimulator(seed=123, default_scenario="normal")
    sim_b = SensorSimulator(seed=123, default_scenario="normal")

    r_a = sim_a.generate_reading(machine_id=1, current_operating_hours=10.0, hours_since_maintenance=5.0)
    r_b = sim_b.generate_reading(machine_id=1, current_operating_hours=10.0, hours_since_maintenance=5.0)

    assert r_a["temperature_c"] == r_b["temperature_c"]
    assert r_a["vibration_mm_s"] == r_b["vibration_mm_s"]
    assert r_a["load_percent"] == r_b["load_percent"]
    assert r_a["data_source"] == "simulated"

    # Fault scenarios produce clear physical shifts vs normal
    sim_normal = SensorSimulator(seed=7, default_scenario="normal")
    sim_cooling = SensorSimulator(seed=7, default_scenario="cooling_failure")
    sim_bearing = SensorSimulator(seed=7, default_scenario="bearing_wear")
    sim_overload = SensorSimulator(seed=7, default_scenario="overload")

    normal = sim_normal.generate_reading(1)
    cooling = sim_cooling.generate_reading(1)
    bearing = sim_bearing.generate_reading(1)
    overload = sim_overload.generate_reading(1)

    assert cooling["temperature_c"] > normal["temperature_c"] + 20
    assert bearing["vibration_mm_s"] > normal["vibration_mm_s"] + 3
    assert overload["load_percent"] > normal["load_percent"] + 25


def test_simulator_control_endpoints(client: TestClient) -> None:
    status_res = client.get("/api/v1/simulator/status")
    assert status_res.status_code == 200
    assert status_res.json()["running"] is False

    scen_res = client.post(
        "/api/v1/simulator/scenario",
        json={"machine_id": 1, "scenario": "cooling_failure"},
    )
    assert scen_res.status_code == 200
    assert scen_res.json()["machine_scenarios"]["1"] == "cooling_failure"
