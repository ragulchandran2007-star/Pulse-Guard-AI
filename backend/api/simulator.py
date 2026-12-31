import asyncio

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from backend.core.config import settings
from backend.db.database import SessionLocal, get_engine
from backend.db.models import Machine, SensorReading
from backend.ml.predictor import predictor
from backend.schemas import (
    SimulatorScenarioRequest,
    SimulatorStartRequest,
    SimulatorStatusResponse,
)
from backend.services.prediction_service import (
    alert_event,
    prediction_event,
    run_prediction_for_reading,
)
from backend.services.ws_manager import ws_manager
from simulator.sensor_simulator import SensorSimulator

router = APIRouter(prefix="/api/v1/simulator", tags=["Simulator"])


class SimulatorController:
    """Manages an optional in-app asyncio simulator task (friendly for single-process hosting)."""

    def __init__(self) -> None:
        self.simulator = SensorSimulator(seed=42, default_scenario="normal")
        self.interval_seconds: float = 2.0
        self.readings_generated: int = 0
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> SimulatorStatusResponse:
        return SimulatorStatusResponse(
            running=self.running,
            interval_seconds=self.interval_seconds,
            seed=self.simulator.seed,
            default_scenario=self.simulator.default_scenario,  # type: ignore[arg-type]
            machine_scenarios=dict(self.simulator.machine_scenarios),
            readings_generated=self.readings_generated,
        )

    async def start(self, interval_seconds: float, seed: int, scenario: str) -> None:
        if self.running:
            return
        self.interval_seconds = interval_seconds
        self.simulator.reset(seed=seed, default_scenario=scenario)
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None

    async def _loop(self) -> None:
        while True:
            try:
                active_engine = get_engine()
                SessionLocal.configure(bind=active_engine)
                db = SessionLocal()
                broadcast_events: list[dict] = []
                try:
                    machines = list(
                        db.scalars(select(Machine).where(Machine.status != "retired")).all()
                    )
                    for machine in machines:
                        payload = self.simulator.generate_reading(
                            machine_id=machine.id,
                            current_operating_hours=machine.total_operating_hours,
                            hours_since_maintenance=machine.hours_since_last_maintenance,
                        )
                        reading = SensorReading(
                            machine_id=machine.id,
                            temperature_c=payload["temperature_c"],
                            vibration_mm_s=payload["vibration_mm_s"],
                            load_percent=payload["load_percent"],
                            operating_hours=payload["operating_hours"],
                            data_source="simulated",
                            fault_scenario=payload["fault_scenario"],
                        )
                        db.add(reading)

                        delta = payload["operating_hours"] - machine.total_operating_hours
                        if delta > 0:
                            machine.total_operating_hours = payload["operating_hours"]
                            machine.hours_since_last_maintenance = round(
                                machine.hours_since_last_maintenance + delta, 2
                            )

                        db.commit()
                        db.refresh(reading)
                        self.readings_generated += 1

                        broadcast_events.append(
                            {
                                "type": "sensor_reading",
                                "data": {
                                    "id": reading.id,
                                    "machine_id": reading.machine_id,
                                    "machine_code": machine.machine_code,
                                    "machine_name": machine.name,
                                    "temperature_c": reading.temperature_c,
                                    "vibration_mm_s": reading.vibration_mm_s,
                                    "load_percent": reading.load_percent,
                                    "operating_hours": reading.operating_hours,
                                    "data_source": reading.data_source,
                                    "fault_scenario": reading.fault_scenario,
                                    "recorded_at": reading.recorded_at.isoformat(),
                                },
                            }
                        )

                        if predictor.is_available():
                            prediction, alert = run_prediction_for_reading(db, machine, reading)
                            broadcast_events.append(prediction_event(machine, prediction))
                            if alert is not None:
                                broadcast_events.append(alert_event(machine, alert))
                finally:
                    db.close()

                for event in broadcast_events:
                    await ws_manager.broadcast_json(event)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Keep the loop resilient; next tick will retry
                pass

            await asyncio.sleep(self.interval_seconds)


controller = SimulatorController()


@router.get("/status", response_model=SimulatorStatusResponse)
def get_simulator_status() -> SimulatorStatusResponse:
    """Return current simulator status, seed, and active fault scenarios."""
    return controller.status()


@router.post("/start", response_model=SimulatorStatusResponse)
async def start_simulator(payload: SimulatorStartRequest) -> SimulatorStatusResponse:
    """Start the reproducible in-app sensor simulator (only when ALLOW_SIMULATED_DATA=true)."""
    if not settings.ALLOW_SIMULATED_DATA:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Simulator is disabled in real-time-only mode (ALLOW_SIMULATED_DATA=false).",
        )
    await controller.start(
        interval_seconds=payload.interval_seconds,
        seed=payload.seed,
        scenario=payload.scenario,
    )
    return controller.status()


@router.post("/stop", response_model=SimulatorStatusResponse)
async def stop_simulator() -> SimulatorStatusResponse:
    """Stop the in-app sensor simulator."""
    await controller.stop()
    return controller.status()


@router.post("/scenario", response_model=SimulatorStatusResponse)
def set_simulator_scenario(payload: SimulatorScenarioRequest) -> SimulatorStatusResponse:
    """Switch fault scenario globally or for a single machine."""
    try:
        controller.simulator.set_scenario(payload.scenario, payload.machine_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return controller.status()
