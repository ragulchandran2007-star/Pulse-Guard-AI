from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.cache import api_cache
from backend.db.database import get_db
from backend.db.models import Machine, MaintenanceHistory, Technician
from backend.schemas import MaintenanceCreate, MaintenanceResponse, MaintenanceUpdate

router = APIRouter(prefix="/api/v1/maintenance", tags=["Maintenance History"])


@router.post("", response_model=MaintenanceResponse, status_code=status.HTTP_201_CREATED)
def record_maintenance(
    payload: MaintenanceCreate,
    db: Session = Depends(get_db),
) -> MaintenanceHistory:
    """Record a maintenance event and update the machine's maintenance-derived ML features."""
    machine = db.get(Machine, payload.machine_id)
    if machine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Machine with id {payload.machine_id} not found.",
        )

    if payload.technician_id is not None:
        technician = db.get(Technician, payload.technician_id)
        if technician is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Technician with id {payload.technician_id} not found.",
            )

    performed_at = payload.performed_at or datetime.now(timezone.utc)
    record = MaintenanceHistory(
        machine_id=payload.machine_id,
        technician_id=payload.technician_id,
        fault_type=payload.fault_type.strip(),
        action_taken=payload.action_taken.strip(),
        downtime_hours=payload.downtime_hours,
        cost=payload.cost,
        performed_at=performed_at,
    )
    db.add(record)

    # Update machine state so subsequent ML predictions reflect the maintenance event
    machine.last_maintenance_at = performed_at
    machine.hours_since_last_maintenance = 0.0
    machine.maintenance_count += 1
    if machine.status == "maintenance":
        machine.status = "active"

    db.commit()
    db.refresh(record)
    return record


@router.get("", response_model=list[MaintenanceResponse])
def list_maintenance_history(
    machine_id: int | None = Query(default=None, gt=0, description="Filter history by machine ID"),
    db: Session = Depends(get_db),
) -> list[MaintenanceHistory]:
    """View maintenance history records, optionally filtered by machine."""
    stmt = select(MaintenanceHistory)
    if machine_id is not None:
        stmt = stmt.where(MaintenanceHistory.machine_id == machine_id)
    stmt = stmt.order_by(MaintenanceHistory.performed_at.desc(), MaintenanceHistory.id.desc())
    return list(db.scalars(stmt).all())


@router.patch("/{record_id}", response_model=MaintenanceResponse)
def update_maintenance_record(
    record_id: int,
    payload: MaintenanceUpdate,
    db: Session = Depends(get_db),
) -> MaintenanceHistory:
    """Edit an existing maintenance log record."""
    record = db.get(MaintenanceHistory, record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Maintenance record with id {record_id} not found.",
        )
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(record, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(record)
    api_cache.invalidate("dashboard:")
    return record


@router.delete("/{record_id}", status_code=status.HTTP_200_OK)
def delete_maintenance_record(
    record_id: int,
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    """Delete a maintenance log record."""
    record = db.get(MaintenanceHistory, record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Maintenance record with id {record_id} not found.",
        )
    db.delete(record)
    db.commit()
    api_cache.invalidate("dashboard:")
    return {"status": "deleted", "id": record_id}
