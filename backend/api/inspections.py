from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.db.models import InspectionSchedule, Machine, Technician
from backend.schemas import (
    InspectionCreate,
    InspectionResponse,
    InspectionStatusUpdate,
)
from backend.services.scheduler import _has_overlap, auto_schedule_inspections

router = APIRouter(prefix="/api/v1/inspections", tags=["Inspection Scheduling"])


@router.get("", response_model=list[InspectionResponse])
def list_inspections(
    schedule_status: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[InspectionSchedule]:
    stmt = select(InspectionSchedule)
    if schedule_status is not None:
        stmt = stmt.where(InspectionSchedule.status == schedule_status)
    stmt = stmt.order_by(asc(InspectionSchedule.scheduled_start))
    return list(db.scalars(stmt).all())


@router.post("", response_model=InspectionResponse, status_code=status.HTTP_201_CREATED)
def create_inspection(
    payload: InspectionCreate,
    db: Session = Depends(get_db),
) -> InspectionSchedule:
    if payload.scheduled_end <= payload.scheduled_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="scheduled_end must be after scheduled_start.",
        )
    if db.get(Machine, payload.machine_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Machine with id {payload.machine_id} not found.",
        )
    if db.get(Technician, payload.technician_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Technician with id {payload.technician_id} not found.",
        )
    if _has_overlap(db, payload.technician_id, payload.scheduled_start, payload.scheduled_end):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Technician already has an overlapping scheduled inspection.",
        )

    schedule = InspectionSchedule(
        machine_id=payload.machine_id,
        technician_id=payload.technician_id,
        priority=payload.priority,
        status="scheduled",
        scheduled_start=payload.scheduled_start,
        scheduled_end=payload.scheduled_end,
        notes=payload.notes.strip(),
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


@router.post("/auto-schedule", response_model=list[InspectionResponse])
def run_auto_scheduler(
    slot_duration_hours: int = Query(default=2, ge=1, le=8),
    db: Session = Depends(get_db),
) -> list[InspectionSchedule]:
    """Automatically schedule inspections for critical and attention machines."""
    return auto_schedule_inspections(db, slot_duration_hours=slot_duration_hours)


@router.patch("/{inspection_id}/status", response_model=InspectionResponse)
def update_inspection_status(
    inspection_id: int,
    payload: InspectionStatusUpdate,
    db: Session = Depends(get_db),
) -> InspectionSchedule:
    schedule = db.get(InspectionSchedule, inspection_id)
    if schedule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Inspection schedule with id {inspection_id} not found.",
        )
    schedule.status = payload.status
    db.commit()
    db.refresh(schedule)
    return schedule
