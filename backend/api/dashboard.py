from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.core.cache import api_cache
from backend.core.config import settings
from backend.db.database import get_db
from backend.db.models import (
    Alert,
    InspectionSchedule,
    Machine,
    MaintenanceHistory,
    Prediction,
    SensorReading,
)

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return aggregated KPIs, health overview, recent alerts, and maintenance activity."""
    bind_id = id(db.get_bind())
    cache_key = f"dashboard:summary:{bind_id}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    machines = list(
        db.scalars(select(Machine).where(Machine.status != "retired").order_by(Machine.id.asc())).all()
    )

    latest_pred_subq = select(Prediction.machine_id, func.max(Prediction.id).label("max_id"))
    if not settings.ALLOW_SIMULATED_DATA:
        latest_pred_subq = latest_pred_subq.where(Prediction.data_source == "physical_iot")
    latest_pred_subq = latest_pred_subq.group_by(Prediction.machine_id).subquery()
    preds = {
        p.machine_id: p
        for p in db.scalars(
            select(Prediction).join(latest_pred_subq, Prediction.id == latest_pred_subq.c.max_id)
        ).all()
    }

    latest_reading_subq = select(SensorReading.machine_id, func.max(SensorReading.id).label("max_id"))
    if not settings.ALLOW_SIMULATED_DATA:
        latest_reading_subq = latest_reading_subq.where(SensorReading.data_source == "physical_iot")
    latest_reading_subq = latest_reading_subq.group_by(SensorReading.machine_id).subquery()
    readings = {
        r.machine_id: r
        for r in db.scalars(
            select(SensorReading).join(
                latest_reading_subq, SensorReading.id == latest_reading_subq.c.max_id
            )
        ).all()
    }

    healthy_count = 0
    attention_count = 0
    critical_count = 0
    machine_overview: list[dict[str, Any]] = []

    for m in machines:
        pred = preds.get(m.id)
        read = readings.get(m.id)
        risk = pred.risk_level if pred else "healthy"
        if risk == "critical":
            critical_count += 1
        elif risk == "attention":
            attention_count += 1
        else:
            healthy_count += 1

        machine_overview.append(
            {
                "id": m.id,
                "machine_code": m.machine_code,
                "name": m.name,
                "machine_type": m.machine_type,
                "location": m.location,
                "status": m.status,
                "total_operating_hours": m.total_operating_hours,
                "hours_since_last_maintenance": m.hours_since_last_maintenance,
                "temperature_c": read.temperature_c if read else None,
                "vibration_mm_s": read.vibration_mm_s if read else None,
                "load_percent": read.load_percent if read else None,
                "data_source": read.data_source if read else None,
                "failure_probability": pred.failure_probability if pred else None,
                "risk_level": risk if pred else "unknown",
                "predicted_fault_type": pred.predicted_fault_type if pred else "Pending Data",
            }
        )

    alerts_stmt = select(Alert)
    if not settings.ALLOW_SIMULATED_DATA:
        alerts_stmt = alerts_stmt.where(Alert.data_source == "physical_iot")
    recent_alerts = [
        {
            "id": a.id,
            "machine_id": a.machine_id,
            "severity": a.severity,
            "title": a.title,
            "status": a.status,
            "data_source": a.data_source,
            "created_at": a.created_at.isoformat(),
        }
        for a in db.scalars(
            alerts_stmt.order_by(desc(Alert.created_at), desc(Alert.id)).limit(8)
        ).all()
    ]

    recent_maintenance = [
        {
            "id": h.id,
            "machine_id": h.machine_id,
            "fault_type": h.fault_type,
            "action_taken": h.action_taken,
            "downtime_hours": h.downtime_hours,
            "cost": h.cost,
            "performed_at": h.performed_at.isoformat(),
        }
        for h in db.scalars(
            select(MaintenanceHistory)
            .order_by(desc(MaintenanceHistory.performed_at), desc(MaintenanceHistory.id))
            .limit(8)
        ).all()
    ]

    open_alerts_stmt = select(func.count(Alert.id)).where(Alert.status == "open")
    if not settings.ALLOW_SIMULATED_DATA:
        open_alerts_stmt = open_alerts_stmt.where(Alert.data_source == "physical_iot")
    open_alerts = db.scalar(open_alerts_stmt) or 0
    scheduled_inspections = (
        db.scalar(
            select(func.count(InspectionSchedule.id)).where(
                InspectionSchedule.status == "scheduled"
            )
        )
        or 0
    )

    result = {
        "kpis": {
            "total_machines": len(machines),
            "healthy_machines": healthy_count,
            "attention_machines": attention_count,
            "critical_machines": critical_count,
            "open_alerts": int(open_alerts),
            "scheduled_inspections": int(scheduled_inspections),
        },
        "machine_overview": machine_overview,
        "recent_alerts": recent_alerts,
        "recent_maintenance": recent_maintenance,
    }
    api_cache.set(cache_key, result, ttl_seconds=15.0)
    return result
