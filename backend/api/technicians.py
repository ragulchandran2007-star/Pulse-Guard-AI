from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.cache import api_cache
from backend.db.database import get_db
from backend.db.models import Technician
from backend.schemas import TechnicianCreate, TechnicianResponse, TechnicianUpdate

router = APIRouter(prefix="/api/v1/technicians", tags=["Technicians"])


@router.post("", response_model=TechnicianResponse, status_code=status.HTTP_201_CREATED)
def create_technician(
    payload: TechnicianCreate,
    db: Session = Depends(get_db),
) -> Technician:
    """Add a new workshop technician."""
    technician = Technician(
        name=payload.name.strip(),
        specialty=payload.specialty.strip(),
        email=payload.email,
        is_available=payload.is_available,
        shift_window=payload.shift_window.strip(),
    )
    db.add(technician)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Technician with email '{technician.email}' already exists.",
        )
    db.refresh(technician)
    return technician


@router.get("", response_model=list[TechnicianResponse])
def list_technicians(
    available_only: bool = Query(default=False, description="Return only available technicians"),
    db: Session = Depends(get_db),
) -> list[Technician]:
    """List workshop technicians."""
    stmt = select(Technician)
    if available_only:
        stmt = stmt.where(Technician.is_available.is_(True))
    stmt = stmt.order_by(Technician.id.asc())
    return list(db.scalars(stmt).all())


@router.patch("/{technician_id}", response_model=TechnicianResponse)
def update_technician(
    technician_id: int,
    payload: TechnicianUpdate,
    db: Session = Depends(get_db),
) -> Technician:
    """Update a technician's details, shift window, or availability."""
    tech = db.get(Technician, technician_id)
    if tech is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Technician with id {technician_id} not found.",
        )
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(tech, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(tech)
    api_cache.invalidate("dashboard:")
    return tech
