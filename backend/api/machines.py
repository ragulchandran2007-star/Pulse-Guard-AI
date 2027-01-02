from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.cache import api_cache
from backend.db.database import get_db
from backend.db.models import Machine
from backend.schemas import MachineCreate, MachineResponse, MachineUpdate

router = APIRouter(prefix="/api/v1/machines", tags=["Machines"])


@router.post("", response_model=MachineResponse, status_code=status.HTTP_201_CREATED)
def create_machine(payload: MachineCreate, db: Session = Depends(get_db)) -> Machine:
    """Register a new workshop machine."""
    machine = Machine(
        machine_code=payload.machine_code.strip().upper(),
        name=payload.name.strip(),
        machine_type=payload.machine_type.strip(),
        location=payload.location.strip(),
        total_operating_hours=payload.total_operating_hours,
        hours_since_last_maintenance=payload.total_operating_hours,
    )
    db.add(machine)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Machine with code '{machine.machine_code}' already exists.",
        )
    db.refresh(machine)
    api_cache.invalidate()
    return machine


@router.get("", response_model=list[MachineResponse])
def list_machines(
    include_retired: bool = Query(default=False, description="Include retired machines"),
    search: str | None = Query(default=None, description="Filter by code, name, type, or location"),
    db: Session = Depends(get_db),
) -> list[Machine]:
    """List all monitored workshop machines."""
    cache_key = f"machines:{id(db.get_bind())}:{include_retired}:{search or ''}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached
    stmt = select(Machine)
    if not include_retired:
        stmt = stmt.where(Machine.status != "retired")
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Machine.machine_code.ilike(pattern),
                Machine.name.ilike(pattern),
                Machine.machine_type.ilike(pattern),
                Machine.location.ilike(pattern),
            )
        )
    stmt = stmt.order_by(Machine.id.asc())
    rows = list(db.scalars(stmt).all())
    api_cache.set(cache_key, rows, ttl_seconds=20.0)
    return rows


@router.get("/{machine_id}", response_model=MachineResponse)
def get_machine(machine_id: int, db: Session = Depends(get_db)) -> Machine:
    """Fetch details for a single machine by ID."""
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Machine with id {machine_id} not found.",
        )
    return machine


@router.patch("/{machine_id}", response_model=MachineResponse)
def update_machine(
    machine_id: int,
    payload: MachineUpdate,
    db: Session = Depends(get_db),
) -> Machine:
    """Update editable fields on an existing machine."""
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Machine with id {machine_id} not found.",
        )

    updates = payload.model_dump(exclude_unset=True)
    if "total_operating_hours" in updates and updates["total_operating_hours"] is not None:
        delta = updates["total_operating_hours"] - machine.total_operating_hours
        if delta > 0:
            machine.hours_since_last_maintenance += delta

    for field, value in updates.items():
        setattr(machine, field, value)

    if "status" in updates:
        machine.is_active = updates["status"] != "retired"

    db.commit()
    db.refresh(machine)
    api_cache.invalidate()
    return machine


@router.delete("/{machine_id}", response_model=MachineResponse)
def retire_machine(machine_id: int, db: Session = Depends(get_db)) -> Machine:
    """Safely retire a machine instead of hard-deleting it, preserving maintenance history."""
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Machine with id {machine_id} not found.",
        )

    machine.status = "retired"
    machine.is_active = False
    db.commit()
    db.refresh(machine)
    api_cache.invalidate()
    return machine
