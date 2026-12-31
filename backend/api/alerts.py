from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.db.models import Alert
from backend.schemas import AlertResponse, AlertStatus, DataSource

router = APIRouter(prefix="/api/v1/alerts", tags=["Alerts"])


@router.get("", response_model=list[AlertResponse])
def list_alerts(
    alert_status: AlertStatus | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    data_source: DataSource | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[Alert]:
    """List alerts with optional status, severity, and data_source filters."""
    stmt = select(Alert)
    if alert_status is not None:
        stmt = stmt.where(Alert.status == alert_status)
    if severity is not None:
        stmt = stmt.where(Alert.severity == severity)
    if data_source is not None:
        stmt = stmt.where(Alert.data_source == data_source)
    stmt = stmt.order_by(desc(Alert.created_at), desc(Alert.id)).limit(limit)
    return list(db.scalars(stmt).all())


@router.patch("/{alert_id}/acknowledge", response_model=AlertResponse)
def acknowledge_alert(alert_id: int, db: Session = Depends(get_db)) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert with id {alert_id} not found.",
        )
    alert.status = "acknowledged"
    db.commit()
    db.refresh(alert)
    return alert


@router.patch("/{alert_id}/resolve", response_model=AlertResponse)
def resolve_alert(alert_id: int, db: Session = Depends(get_db)) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert with id {alert_id} not found.",
        )
    alert.status = "resolved"
    alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert
