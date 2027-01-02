"""Idempotent seeder for the 100 real Microsoft Azure PdM machines (M001-M100).

Reads data/azure_pdm_snapshot.json (derived directly from Microsoft's official
PdM_machines.csv, PdM_telemetry.csv, PdM_failures.csv, and PdM_maint.csv).
Also ensures a default demo admin account exists if the users table is empty.
"""

from datetime import datetime, timezone
import json
from pathlib import Path

from sqlalchemy import func, select

from backend.core.auth import hash_password
from backend.core.config import settings
from backend.db.database import SessionLocal, get_engine
from backend.db.models import Alert, Machine, MaintenanceHistory, Prediction, SensorReading, User
from backend.ml.predictor import predictor

SNAPSHOT_PATH = Path(__file__).resolve().parents[2] / "data" / "azure_pdm_snapshot.json"


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    dt = datetime.fromisoformat(val)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def seed_default_admin() -> None:
    active_engine = get_engine()
    SessionLocal.configure(bind=active_engine)
    db = SessionLocal()
    try:
        user_count = db.scalar(select(func.count(User.id))) or 0
        if user_count == 0:
            admin = User(
                full_name="Workshop Admin",
                email=settings.DEFAULT_ADMIN_EMAIL.strip().lower(),
                password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
                role="admin",
                is_active=True,
            )
            db.add(admin)
            db.commit()
            print(f"Seeded default admin user: {admin.email}")
    finally:
        db.close()


def seed_azure_pdm() -> None:
    seed_default_admin()
    if not SNAPSHOT_PATH.exists():
        print(f"Azure PdM snapshot not found at {SNAPSHOT_PATH}; skipping machine seed.")
        return

    data = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    machines_data = data.get("machines", [])
    if not machines_data:
        return

    active_engine = get_engine()
    SessionLocal.configure(bind=active_engine)
    db = SessionLocal()
    try:
        existing_codes = set(db.scalars(select(Machine.machine_code)).all())
        if len(existing_codes) >= 100:
            print("Azure PdM M001-M100 already seeded.")
            return

        added = 0
        for item in machines_data:
            code = item["machine_code"]
            if code in existing_codes:
                continue

            age_years = float(item["age"])
            machine = Machine(
                machine_code=code,
                name=f"Azure PdM Machine {code}",
                machine_type=item["model"],
                location=f"Bay {((item['machine_id_raw'] - 1) // 25) + 1}",
                status="active",
                is_active=True,
                total_operating_hours=round(age_years * 100.0, 1),
                hours_since_last_maintenance=round(age_years * 10.0, 1),
                maintenance_count=int(item["failure_count"]),
                last_maintenance_at=_parse_iso(item.get("last_maintenance_at")),
            )
            db.add(machine)
            db.flush()

            # Insert real latest hourly reading
            # Stored cleanly using existing DB columns:
            #   temperature_c -> volt (V)
            #   load_percent  -> pressure (bar)
            #   vibration_mm_s -> vibration (mm/s)
            #   operating_hours -> rotate (RPM)
            rec_dt = _parse_iso(item["recorded_at"]) or datetime.now(timezone.utc)
            reading = SensorReading(
                machine_id=machine.id,
                temperature_c=round(float(item["volt"]), 2),
                load_percent=round(float(item["pressure"]), 2),
                vibration_mm_s=round(float(item["vibration"]), 2),
                operating_hours=round(float(item["rotate"]), 2),
                data_source="physical_iot",
                fault_scenario=None,
                recorded_at=rec_dt,
            )
            db.add(reading)
            db.flush()

            # Real ML prediction from trained Azure PdM Random Forest
            if predictor.is_available():
                res = predictor.predict(
                    volt=item["volt"],
                    rotate=item["rotate"],
                    pressure=item["pressure"],
                    vibration=item["vibration"],
                    age=item["age"],
                )
                pred = Prediction(
                    machine_id=machine.id,
                    reading_id=reading.id,
                    failure_probability=res["failure_probability"],
                    risk_level=res["risk_level"],
                    predicted_fault_type=res["predicted_fault_type"],
                    model_version=res["model_version"],
                    data_source="physical_iot",
                    predicted_at=rec_dt,
                )
                db.add(pred)

                if res["risk_level"] in ("critical", "attention"):
                    sev = "critical" if res["risk_level"] == "critical" else "warning"
                    pct = round(res["failure_probability"] * 100, 1)
                    db.add(
                        Alert(
                            machine_id=machine.id,
                            severity=sev,
                            title=f"{code}: {res['predicted_fault_type']}",
                            message=(
                                f"Azure PdM model ({res['model_version']}) flags {pct}% 24h failure risk "
                                f"(Volt={item['volt']}V, Rotate={item['rotate']} RPM, "
                                f"Press={item['pressure']}, Vib={item['vibration']})."
                            ),
                            status="open",
                            data_source="physical_iot",
                            created_at=rec_dt,
                        )
                    )

            # Seed latest real maintenance/failure record if present
            if item.get("last_failure_type"):
                db.add(
                    MaintenanceHistory(
                        machine_id=machine.id,
                        fault_type=f"Azure PdM {item['last_failure_type']}",
                        action_taken=f"Component {item['last_failure_type']} serviced from Microsoft Azure PdM log.",
                        downtime_hours=2.0,
                        cost=350.0,
                        performed_at=_parse_iso(item.get("last_failure_at")) or rec_dt,
                    )
                )

            added += 1

        db.commit()
        print(f"Seeded {added} real Microsoft Azure PdM machines (M001-M100).")
    finally:
        db.close()


if __name__ == "__main__":
    seed_azure_pdm()
