import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.db.models import Machine, MaintenanceHistory, Prediction, SensorReading
from backend.schemas import DataSource

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])


@router.get("/export")
def export_report_csv(
    report_type: str = Query(default="maintenance", pattern="^(maintenance|readings|predictions)$"),
    data_source: DataSource | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export workshop data as a clean CSV file for reporting and analytics."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    machines = {m.id: m.machine_code for m in db.scalars(select(Machine)).all()}

    if report_type == "maintenance":
        writer.writerow(["ID", "Machine Code", "Fault Type", "Action Taken", "Downtime (hrs)", "Cost", "Performed At"])
        rows = db.scalars(
            select(MaintenanceHistory).order_by(desc(MaintenanceHistory.performed_at))
        ).all()
        for r in rows:
            writer.writerow([
                r.id,
                machines.get(r.machine_id, r.machine_id),
                r.fault_type,
                r.action_taken,
                r.downtime_hours,
                r.cost,
                r.performed_at.isoformat(),
            ])
        filename = "maintenance_report.csv"

    elif report_type == "predictions":
        writer.writerow(["ID", "Machine Code", "Failure Probability", "Risk Level", "Predicted Fault", "Model Version", "Data Source", "Predicted At"])
        stmt = select(Prediction)
        if data_source is not None:
            stmt = stmt.where(Prediction.data_source == data_source)
        rows = db.scalars(stmt.order_by(desc(Prediction.predicted_at)).limit(1000)).all()
        for r in rows:
            writer.writerow([
                r.id,
                machines.get(r.machine_id, r.machine_id),
                r.failure_probability,
                r.risk_level,
                r.predicted_fault_type,
                r.model_version,
                r.data_source,
                r.predicted_at.isoformat(),
            ])
        filename = "predictions_report.csv"

    else:
        writer.writerow(["ID", "Machine Code", "Temperature (C)", "Vibration (mm/s)", "Load (%)", "Operating Hours", "Data Source", "Scenario", "Recorded At"])
        stmt = select(SensorReading)
        if data_source is not None:
            stmt = stmt.where(SensorReading.data_source == data_source)
        rows = db.scalars(stmt.order_by(desc(SensorReading.recorded_at)).limit(1000)).all()
        for r in rows:
            writer.writerow([
                r.id,
                machines.get(r.machine_id, r.machine_id),
                r.temperature_c,
                r.vibration_mm_s,
                r.load_percent,
                r.operating_hours,
                r.data_source,
                r.fault_scenario or "",
                r.recorded_at.isoformat(),
            ])
        filename = "sensor_readings_report.csv"

    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
