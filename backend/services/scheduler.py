from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import InspectionSchedule, Machine, Prediction, Technician


def _has_overlap(
    db: Session,
    technician_id: int,
    start: datetime,
    end: datetime,
) -> bool:
    """Return True if technician already has a scheduled inspection overlapping [start, end]."""
    overlapping = db.scalars(
        select(InspectionSchedule).where(
            InspectionSchedule.technician_id == technician_id,
            InspectionSchedule.status == "scheduled",
            InspectionSchedule.scheduled_start < end,
            InspectionSchedule.scheduled_end > start,
        )
    ).first()
    return overlapping is not None


def auto_schedule_inspections(
    db: Session,
    slot_duration_hours: int = 2,
    start_from: datetime | None = None,
) -> list[InspectionSchedule]:
    """Assign high-risk machines to available technicians without double-booking.

    Priority order: highest ML failure_probability first (critical -> attention).
    """
    base_time = start_from or (
        datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        + timedelta(hours=1)
    )

    # Latest prediction per active machine
    latest_pred_subq = (
        select(
            Prediction.machine_id,
            func.max(Prediction.id).label("max_id"),
        )
        .group_by(Prediction.machine_id)
        .subquery()
    )

    rows = db.execute(
        select(Machine, Prediction)
        .join(latest_pred_subq, Machine.id == latest_pred_subq.c.machine_id)
        .join(Prediction, Prediction.id == latest_pred_subq.c.max_id)
        .where(
            Machine.status != "retired",
            Prediction.risk_level.in_(["critical", "attention"]),
        )
        .order_by(Prediction.failure_probability.desc())
    ).all()

    technicians = list(
        db.scalars(
            select(Technician)
            .where(Technician.is_available.is_(True))
            .order_by(Technician.id.asc())
        ).all()
    )
    if not technicians or not rows:
        return []

    created: list[InspectionSchedule] = []

    for machine, prediction in rows:
        # Skip machines that already have an upcoming scheduled inspection
        existing = db.scalars(
            select(InspectionSchedule).where(
                InspectionSchedule.machine_id == machine.id,
                InspectionSchedule.status == "scheduled",
            )
        ).first()
        if existing is not None:
            continue

        # Find the earliest non-overlapping slot across available technicians
        assigned = None
        for slot_offset in range(0, 48):
            slot_start = base_time + timedelta(hours=slot_offset * slot_duration_hours)
            slot_end = slot_start + timedelta(hours=slot_duration_hours)
            for tech in technicians:
                if not _has_overlap(db, tech.id, slot_start, slot_end):
                    assigned = (tech, slot_start, slot_end)
                    break
            if assigned is not None:
                break

        if assigned is None:
            continue

        tech, slot_start, slot_end = assigned
        priority = "critical" if prediction.risk_level == "critical" else "high"
        pct = round(prediction.failure_probability * 100, 1)
        schedule = InspectionSchedule(
            machine_id=machine.id,
            technician_id=tech.id,
            priority=priority,
            status="scheduled",
            scheduled_start=slot_start,
            scheduled_end=slot_end,
            notes=(
                f"Auto-scheduled: {prediction.predicted_fault_type} "
                f"({pct}% predicted risk via {prediction.model_version})."
            ),
        )
        db.add(schedule)
        db.commit()
        db.refresh(schedule)
        created.append(schedule)

    return created
