"""Idempotent demo data seeder & safe reset endpoints for showcasing all 9 pages."""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.core.cache import api_cache
from backend.db.database import get_db
from backend.db.models import (
    Alert,
    InspectionSchedule,
    Machine,
    MaintenanceHistory,
    Prediction,
    SensorReading,
    Technician,
)

router = APIRouter(prefix="/api/v1/demo", tags=["Demo Data"])


@router.post("/seed")
def seed_sample_workshop_data(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Populate realistic sample machines, technicians, maintenance logs, schedules, and alerts.

    Safe to call multiple times (idempotent) and strictly tags synthetic alerts/readings
    as data_source='simulated'.
    """
    now = datetime.now(timezone.utc)
    counts: dict[str, int] = {
        "machines": 0,
        "technicians": 0,
        "maintenance_history": 0,
        "inspection_schedules": 0,
        "alerts": 0,
        "sensor_readings": 0,
    }

    # 1. Sample Machines
    sample_machines = [
        ("CNC-101", "CNC Turning Lathe #1", "CNC Lathe", "Bay A", 420.5, 118.0),
        ("PRESS-202", "Hydraulic Press #2", "Hydraulic Press", "Bay B", 685.0, 260.0),
        ("MILL-303", "Vertical Milling Unit", "Milling Machine", "Bay A", 312.2, 74.0),
        ("COMP-404", "Rotary Air Compressor", "Air Compressor", "Utility Room", 940.0, 305.0),
    ]
    existing_codes = set(db.scalars(select(Machine.machine_code)).all())
    for code, name, mtype, loc, hours, since in sample_machines:
        if code not in existing_codes:
            db.add(
                Machine(
                    machine_code=code,
                    name=name,
                    machine_type=mtype,
                    location=loc,
                    status="active",
                    is_active=True,
                    total_operating_hours=hours,
                    hours_since_last_maintenance=since,
                )
            )
            counts["machines"] += 1
    db.commit()

    machines = list(db.scalars(select(Machine).where(Machine.status != "retired").order_by(Machine.id.asc())).all())
    if not machines:
        return {"status": "skipped", "added": counts}

    # 2. Sample Technicians
    sample_techs = [
        ("Riya Sharma", "Hydraulics & Seals", "riya.sharma@workshop.local", "08:00-16:00", True),
        ("Karan Patel", "Spindle & Bearings", "karan.patel@workshop.local", "09:00-17:00", True),
        ("Ananya Nair", "Electrical & PLC", "ananya.nair@workshop.local", "10:00-18:00", True),
        ("Vikram Rao", "Thermal & Cooling", "vikram.rao@workshop.local", "09:00-17:00", False),
    ]
    existing_emails = set(db.scalars(select(Technician.email)).all())
    for name, spec, email, shift, avail in sample_techs:
        if email not in existing_emails:
            db.add(
                Technician(
                    name=name,
                    specialty=spec,
                    email=email,
                    shift_window=shift,
                    is_available=avail,
                )
            )
            counts["technicians"] += 1
    db.commit()
    techs = list(db.scalars(select(Technician).order_by(Technician.id.asc())).all())

    # 3. Sample Maintenance History (only if empty)
    if (db.scalar(select(func.count(MaintenanceHistory.id))) or 0) == 0:
        sample_maint = [
            (0, 0, "Bearing Wear", "Replaced spindle bearing and applied synthetic grease.", 2.5, 420.0, 12),
            (1 % len(machines), 1 % len(techs), "Hydraulic Pressure Drop", "Replaced worn seal kit and bled hydraulic circuit.", 3.0, 610.0, 8),
            (2 % len(machines), 2 % len(techs), "Coolant Pump Fault", "Cleared clogged coolant filter and tested flow rate.", 1.5, 185.0, 5),
            (3 % len(machines), 0, "Electrical Overload", "Reset thermal relay and tightened busbar terminals.", 1.0, 140.0, 3),
            (0, 1 % len(techs), "Belt Alignment", "Tensioned drive belt and recalibrated pulley alignment.", 1.2, 110.0, 1),
        ]
        for m_idx, t_idx, fault, action, down, cost, days_ago in sample_maint:
            db.add(
                MaintenanceHistory(
                    machine_id=machines[m_idx].id,
                    technician_id=techs[t_idx].id if techs else None,
                    fault_type=fault,
                    action_taken=action,
                    downtime_hours=down,
                    cost=cost,
                    performed_at=now - timedelta(days=days_ago),
                )
            )
            counts["maintenance_history"] += 1
        db.commit()

    # 4. Sample Inspection Schedules (only if empty)
    if (db.scalar(select(func.count(InspectionSchedule.id))) or 0) == 0 and techs:
        base = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=2)
        sample_sched = [
            (0, 0, "critical", "scheduled", 0, 2, "Urgent thermal & bearing inspection recommended by ML risk."),
            (1 % len(machines), 1 % len(techs), "high", "scheduled", 2, 4, "Check hydraulic pressure regulator and seal wear."),
            (2 % len(machines), 2 % len(techs), "medium", "completed", -6, -4, "Routine calibration completed within tolerance."),
        ]
        for m_idx, t_idx, prio, st, s_off, e_off, notes in sample_sched:
            db.add(
                InspectionSchedule(
                    machine_id=machines[m_idx].id,
                    technician_id=techs[t_idx].id,
                    priority=prio,
                    status=st,
                    scheduled_start=base + timedelta(hours=s_off),
                    scheduled_end=base + timedelta(hours=e_off),
                    notes=notes,
                )
            )
            counts["inspection_schedules"] += 1
        db.commit()

    # 5. Sample Alerts (only if empty, explicitly tagged 'simulated')
    if (db.scalar(select(func.count(Alert.id))) or 0) == 0:
        sample_alerts = [
            (0, "critical", "Elevated Thermal & Load Stress", "Predicted risk crossed critical threshold (T=86.4°C, V=5.8 mm/s).", "open"),
            (1 % len(machines), "warning", "Gradual Bearing Vibration Drift", "Vibration trending above 4.5 mm/s warning limit over recent readings.", "open"),
            (2 % len(machines), "warning", "Maintenance Interval Approaching", "Machine approaching 300 hours since last logged service.", "acknowledged"),
            (3 % len(machines), "warning", "Transient Load Spike", "Short peak load resolved after cycle reset.", "resolved"),
        ]
        for m_idx, sev, title, msg, st in sample_alerts:
            db.add(
                Alert(
                    machine_id=machines[m_idx].id,
                    severity=sev,
                    title=f"{machines[m_idx].machine_code}: {title}",
                    message=msg,
                    status=st,
                    data_source="simulated",
                    resolved_at=now if st == "resolved" else None,
                )
            )
            counts["alerts"] += 1
        db.commit()

    # 6. Sample Sensor Readings (only if empty, explicitly tagged 'simulated')
    if (db.scalar(select(func.count(SensorReading.id))) or 0) == 0:
        for i in range(6):
            ts = now - timedelta(minutes=(6 - i) * 5)
            db.add(
                SensorReading(
                    machine_id=machines[0].id,
                    temperature_c=round(61.5 + i * 2.1, 1),
                    vibration_mm_s=round(2.1 + i * 0.35, 2),
                    load_percent=round(66.0 + i * 3.0, 1),
                    operating_hours=round(machines[0].total_operating_hours + i * 0.1, 2),
                    data_source="simulated",
                    fault_scenario="normal",
                    recorded_at=ts,
                )
            )
            counts["sensor_readings"] += 1
        db.commit()

    api_cache.invalidate("dashboard:")
    return {"status": "seeded", "added": counts}


@router.post("/reset")
def reset_operational_data(db: Session = Depends(get_db)) -> dict[str, str]:
    """Clear alerts, schedules, maintenance logs, predictions, and readings (keeps users & machines)."""
    db.execute(delete(Alert))
    db.execute(delete(InspectionSchedule))
    db.execute(delete(MaintenanceHistory))
    db.execute(delete(Prediction))
    db.execute(delete(SensorReading))
    db.commit()
    api_cache.invalidate("dashboard:")
    return {"status": "reset_complete"}
