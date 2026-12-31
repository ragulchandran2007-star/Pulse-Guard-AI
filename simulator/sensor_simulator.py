"""Reproducible, seeded workshop sensor simulator with configurable fault scenarios.

Can be used either:
1. Inside the FastAPI backend via SimulatorManager (great for free-tier cloud demos).
2. Standalone from a terminal:
       python -m simulator.sensor_simulator --api-url http://127.0.0.1:8000 --interval 2 --seed 42
"""

import argparse
import random
import time
from datetime import datetime, timezone
from typing import Any

import httpx

VALID_SCENARIOS = ("normal", "bearing_wear", "cooling_failure", "overload")


class SensorSimulator:
    """Deterministic simulator generating realistic temperature, vibration, load, and hours."""

    def __init__(self, seed: int = 42, default_scenario: str = "normal") -> None:
        if default_scenario not in VALID_SCENARIOS:
            raise ValueError(f"Unknown scenario '{default_scenario}'. Choose from {VALID_SCENARIOS}.")
        self.seed = seed
        self.rng = random.Random(seed)
        self.default_scenario = default_scenario
        self.machine_scenarios: dict[int, str] = {}
        self.step_counts: dict[int, int] = {}

    def reset(self, seed: int | None = None, default_scenario: str | None = None) -> None:
        if seed is not None:
            self.seed = seed
        if default_scenario is not None:
            if default_scenario not in VALID_SCENARIOS:
                raise ValueError(f"Unknown scenario '{default_scenario}'.")
            self.default_scenario = default_scenario
        self.rng = random.Random(self.seed)
        self.step_counts.clear()

    def set_scenario(self, scenario: str, machine_id: int | None = None) -> None:
        if scenario not in VALID_SCENARIOS:
            raise ValueError(f"Unknown scenario '{scenario}'. Choose from {VALID_SCENARIOS}.")
        if machine_id is None:
            self.default_scenario = scenario
            self.machine_scenarios.clear()
        else:
            self.machine_scenarios[machine_id] = scenario

    def generate_reading(
        self,
        machine_id: int,
        current_operating_hours: float = 0.0,
        hours_since_maintenance: float = 0.0,
    ) -> dict[str, Any]:
        """Generate one realistic, reproducible reading tagged with data_source='simulated'."""
        step = self.step_counts.get(machine_id, 0) + 1
        self.step_counts[machine_id] = step

        scenario = self.machine_scenarios.get(machine_id, self.default_scenario)

        # Gentle baseline wear factor driven by hours since last maintenance
        wear = min(hours_since_maintenance / 500.0, 1.0)

        # Baseline normal operating values
        temperature_c = 55.0 + (wear * 8.0) + self.rng.gauss(0.0, 1.5)
        vibration_mm_s = 1.6 + (wear * 0.9) + self.rng.gauss(0.0, 0.18)
        load_percent = 62.0 + self.rng.gauss(0.0, 4.5)

        # Progressive fault scenario offsets
        progression = min(step * 0.08, 1.0)
        if scenario == "bearing_wear":
            vibration_mm_s += 4.5 + (progression * 5.0)
            temperature_c += 8.0 + (progression * 6.0)
        elif scenario == "cooling_failure":
            temperature_c += 26.0 + (progression * 22.0)
            load_percent += 6.0
        elif scenario == "overload":
            load_percent += 32.0 + (progression * 12.0)
            temperature_c += 18.0 + (progression * 10.0)
            vibration_mm_s += 2.2 + (progression * 2.0)

        operating_hours = round(current_operating_hours + 0.05, 2)

        return {
            "machine_id": machine_id,
            "temperature_c": round(max(-20.0, min(250.0, temperature_c)), 2),
            "vibration_mm_s": round(max(0.0, min(100.0, vibration_mm_s)), 3),
            "load_percent": round(max(0.0, min(150.0, load_percent)), 2),
            "operating_hours": operating_hours,
            "data_source": "simulated",
            "fault_scenario": scenario,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }


def run_cli(api_url: str, interval: float, seed: int, scenario: str, max_ticks: int) -> None:
    base_url = api_url.rstrip("/")
    sim = SensorSimulator(seed=seed, default_scenario=scenario)
    tick = 0
    print(f"Starting standalone simulator -> {base_url} (seed={seed}, scenario={scenario})")

    with httpx.Client(timeout=10.0) as client:
        while max_ticks == 0 or tick < max_ticks:
            machines_resp = client.get(f"{base_url}/api/v1/machines")
            machines_resp.raise_for_status()
            machines = machines_resp.json()

            if not machines:
                print("No active machines found. Add a machine via POST /api/v1/machines first.")
                time.sleep(interval)
                continue

            for m in machines:
                reading = sim.generate_reading(
                    machine_id=m["id"],
                    current_operating_hours=m["total_operating_hours"],
                    hours_since_maintenance=m["hours_since_last_maintenance"],
                )
                ingest_resp = client.post(f"{base_url}/api/v1/sensors/ingest", json=reading)
                ingest_resp.raise_for_status()
                print(
                    f"[{m['machine_code']}] T={reading['temperature_c']}°C "
                    f"V={reading['vibration_mm_s']}mm/s L={reading['load_percent']}% "
                    f"src={reading['data_source']} scenario={reading['fault_scenario']}"
                )

            tick += 1
            if max_ticks == 0 or tick < max_ticks:
                time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Workshop Machine Sensor Simulator")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--scenario", choices=VALID_SCENARIOS, default="normal")
    parser.add_argument("--max-ticks", type=int, default=0, help="0 means run forever")
    args = parser.parse_args()
    run_cli(args.api_url, args.interval, args.seed, args.scenario, args.max_ticks)
