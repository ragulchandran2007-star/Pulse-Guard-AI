from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.core.cache import api_cache
from backend.core.config import settings
from backend.db.database import get_db
from backend.db.models import Machine, SensorReading
from backend.ml.predictor import predictor
from backend.schemas import DataSource, SensorIngestRequest, SensorReadingResponse
from backend.services.prediction_service import (
    alert_event,
    prediction_event,
    run_prediction_for_reading,
)
from backend.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1", tags=["Sensors"])


@router.post(
    "/sensors/ingest",
    response_model=SensorReadingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_sensor_reading(
    payload: SensorIngestRequest,
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> SensorReading:
    """Receive a single reading from a physical IoT sensor (or simulator if enabled)."""
    if payload.data_source == "simulated" and not settings.ALLOW_SIMULATED_DATA:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Simulated data is disabled. Send real-time readings with data_source='physical_iot'.",
        )
    if payload.data_source == "physical_iot" and settings.IOT_API_KEY:
        if x_api_key != settings.IOT_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing X-API-Key header for physical_iot reading.",
            )

    machine = db.get(Machine, payload.machine_id)
    if machine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Machine with id {payload.machine_id} not found.",
        )

    recorded_at = payload.recorded_at or datetime.now(timezone.utc)
    reading = SensorReading(
        machine_id=payload.machine_id,
        temperature_c=round(payload.temperature_c, 2),
        vibration_mm_s=round(payload.vibration_mm_s, 3),
        load_percent=round(payload.load_percent, 2),
        operating_hours=round(payload.operating_hours, 2),
        data_source=payload.data_source,
        fault_scenario=payload.fault_scenario if payload.data_source == "simulated" else None,
        recorded_at=recorded_at,
    )
    db.add(reading)

    # Keep machine operating hours & maintenance-derived wear feature in sync
    if payload.operating_hours > machine.total_operating_hours:
        delta = payload.operating_hours - machine.total_operating_hours
        machine.total_operating_hours = round(payload.operating_hours, 2)
        machine.hours_since_last_maintenance = round(
            machine.hours_since_last_maintenance + delta, 2
        )

    db.commit()
    db.refresh(reading)
    api_cache.invalidate("dashboard:")

    # Broadcast live update to all connected WebSocket dashboard clients
    await ws_manager.broadcast_json(
        {
            "type": "sensor_reading",
            "data": {
                "id": reading.id,
                "machine_id": reading.machine_id,
                "machine_code": machine.machine_code,
                "machine_name": machine.name,
                "temperature_c": reading.temperature_c,
                "vibration_mm_s": reading.vibration_mm_s,
                "load_percent": reading.load_percent,
                "operating_hours": reading.operating_hours,
                "data_source": reading.data_source,
                "fault_scenario": reading.fault_scenario,
                "recorded_at": reading.recorded_at.isoformat(),
            },
        }
    )

    # Run real ML prediction automatically if the trained model artifact exists
    if predictor.is_available():
        prediction, alert = run_prediction_for_reading(db, machine, reading)
        await ws_manager.broadcast_json(prediction_event(machine, prediction))
        if alert is not None:
            await ws_manager.broadcast_json(alert_event(machine, alert))

    return reading


@router.get("/machines/{machine_id}/readings", response_model=list[SensorReadingResponse])
def get_machine_readings(
    machine_id: int,
    limit: int = Query(default=100, ge=1, le=1000),
    data_source: DataSource | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[SensorReading]:
    """Fetch recent sensor readings for a specific machine (newest first)."""
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Machine with id {machine_id} not found.",
        )

    stmt = select(SensorReading).where(SensorReading.machine_id == machine_id)
    if data_source is not None:
        stmt = stmt.where(SensorReading.data_source == data_source)
    stmt = stmt.order_by(desc(SensorReading.recorded_at), desc(SensorReading.id)).limit(limit)
    return list(db.scalars(stmt).all())


@router.get("/sensors/latest", response_model=list[SensorReadingResponse])
def get_latest_readings(
    data_source: DataSource | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[SensorReading]:
    """Fetch the most recent sensor reading for each machine."""
    subq = select(
        SensorReading.machine_id,
        func.max(SensorReading.id).label("max_id"),
    )
    if data_source is not None:
        subq = subq.where(SensorReading.data_source == data_source)
    subq = subq.group_by(SensorReading.machine_id).subquery()

    stmt = (
        select(SensorReading)
        .join(subq, SensorReading.id == subq.c.max_id)
        .order_by(SensorReading.machine_id.asc())
    )
    return list(db.scalars(stmt).all())
