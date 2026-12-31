from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.db.models import Alert, Machine, Prediction, SensorReading, SystemSettings
from backend.ml.predictor import predictor


def get_or_create_settings(db: Session) -> SystemSettings:
    row = db.get(SystemSettings, 1)
    if row is None:
        row = SystemSettings(id=1)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def run_prediction_for_reading(
    db: Session,
    machine: Machine,
    reading: SensorReading,
    create_alert: bool = True,
) -> tuple[Prediction, Alert | None]:
    """Run real ML model inference for a sensor reading and persist Prediction (+ Alert)."""
    cfg = get_or_create_settings(db)
    result = predictor.predict(
        temperature_c=reading.temperature_c,
        load_percent=reading.load_percent,
        vibration_mm_s=reading.vibration_mm_s,
        hours_since_maintenance=machine.hours_since_last_maintenance,
        warning_threshold=cfg.warning_prob_threshold,
        critical_threshold=cfg.critical_prob_threshold,
    )

    prediction = Prediction(
        machine_id=machine.id,
        reading_id=reading.id,
        failure_probability=result["failure_probability"],
        risk_level=result["risk_level"],
        predicted_fault_type=result["predicted_fault_type"],
        model_version=result["model_version"],
        data_source=reading.data_source,
        predicted_at=datetime.now(timezone.utc),
    )
    db.add(prediction)

    alert: Alert | None = None
    if create_alert and prediction.risk_level in ("attention", "critical"):
        # Avoid spamming duplicate open alerts for the same machine & severity
        existing_open = db.scalars(
            select(Alert)
            .where(
                Alert.machine_id == machine.id,
                Alert.status == "open",
                Alert.severity == ("critical" if prediction.risk_level == "critical" else "warning"),
                Alert.data_source == reading.data_source,
            )
            .order_by(desc(Alert.created_at))
        ).first()

        if existing_open is None:
            severity = "critical" if prediction.risk_level == "critical" else "warning"
            pct = round(prediction.failure_probability * 100, 1)
            alert = Alert(
                machine_id=machine.id,
                severity=severity,
                title=f"{machine.machine_code}: {prediction.predicted_fault_type}",
                message=(
                    f"ML model ({prediction.model_version}) predicts {pct}% failure probability "
                    f"(T={reading.temperature_c}°C, V={reading.vibration_mm_s} mm/s, "
                    f"L={reading.load_percent}%)."
                ),
                status="open",
                data_source=reading.data_source,
            )
            db.add(alert)

    db.commit()
    db.refresh(prediction)
    if alert is not None:
        db.refresh(alert)
    return prediction, alert


def prediction_event(machine: Machine, prediction: Prediction) -> dict[str, Any]:
    return {
        "type": "prediction",
        "data": {
            "id": prediction.id,
            "machine_id": prediction.machine_id,
            "machine_code": machine.machine_code,
            "reading_id": prediction.reading_id,
            "failure_probability": prediction.failure_probability,
            "risk_level": prediction.risk_level,
            "predicted_fault_type": prediction.predicted_fault_type,
            "model_version": prediction.model_version,
            "data_source": prediction.data_source,
            "predicted_at": prediction.predicted_at.isoformat(),
        },
    }


def alert_event(machine: Machine, alert: Alert) -> dict[str, Any]:
    return {
        "type": "alert",
        "data": {
            "id": alert.id,
            "machine_id": alert.machine_id,
            "machine_code": machine.machine_code,
            "severity": alert.severity,
            "title": alert.title,
            "message": alert.message,
            "status": alert.status,
            "data_source": alert.data_source,
            "created_at": alert.created_at.isoformat(),
        },
    }
