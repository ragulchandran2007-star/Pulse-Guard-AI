from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.schemas import SystemSettingsResponse, SystemSettingsUpdate
from backend.services.prediction_service import get_or_create_settings

router = APIRouter(prefix="/api/v1/settings", tags=["Settings"])


@router.get("", response_model=SystemSettingsResponse)
def get_settings(db: Session = Depends(get_db)):
    return get_or_create_settings(db)


@router.patch("", response_model=SystemSettingsResponse)
def update_settings(payload: SystemSettingsUpdate, db: Session = Depends(get_db)):
    cfg = get_or_create_settings(db)
    updates = payload.model_dump(exclude_unset=True)

    new_warn = updates.get("warning_prob_threshold", cfg.warning_prob_threshold)
    new_crit = updates.get("critical_prob_threshold", cfg.critical_prob_threshold)
    if new_warn >= new_crit:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="warning_prob_threshold must be less than critical_prob_threshold.",
        )

    for key, value in updates.items():
        setattr(cfg, key, value)
    db.commit()
    db.refresh(cfg)
    return cfg


@router.post("/reset", response_model=SystemSettingsResponse)
def reset_settings_to_defaults(db: Session = Depends(get_db)):
    """Reset all risk and alert thresholds back to factory defaults."""
    cfg = get_or_create_settings(db)
    cfg.warning_prob_threshold = 0.35
    cfg.critical_prob_threshold = 0.70
    cfg.temp_warning_c = 75.0
    cfg.vibration_warning_mm_s = 4.5
    db.commit()
    db.refresh(cfg)
    return cfg
