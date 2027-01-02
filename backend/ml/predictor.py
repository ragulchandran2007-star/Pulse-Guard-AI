"""Real-only ML inference loader for the Microsoft Azure PdM dataset.

Strictly uses the trained Scikit-learn Pipeline saved by backend/ml/train.py.
Never generates hardcoded probabilities or random numbers.
"""

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_PATH = ARTIFACT_DIR / "failure_model.joblib"
METRICS_PATH = ARTIFACT_DIR / "model_metrics.json"


class FailurePredictor:
    """Loads the trained pipeline and predicts 24-hour machine failure probability."""

    def __init__(self, model_path: Path = MODEL_PATH, metrics_path: Path = METRICS_PATH) -> None:
        self.model_path = model_path
        self.metrics_path = metrics_path
        self._pipeline: Any | None = None
        self._metrics: dict[str, Any] | None = None

    def is_available(self) -> bool:
        return self.model_path.exists()

    def _load(self) -> Any:
        if self._pipeline is None:
            if not self.model_path.exists():
                raise RuntimeError(
                    "Trained ML model artifact not found. Run `python -m backend.ml.train` first."
                )
            self._pipeline = joblib.load(self.model_path)
        return self._pipeline

    def get_metrics(self) -> dict[str, Any]:
        if self._metrics is None:
            if not self.metrics_path.exists():
                raise RuntimeError(
                    "Model metrics report not found. Run `python -m backend.ml.train` first."
                )
            self._metrics = json.loads(self.metrics_path.read_text(encoding="utf-8"))
        return self._metrics

    def predict(
        self,
        volt: float | None = None,
        rotate: float | None = None,
        pressure: float | None = None,
        vibration: float | None = None,
        age: float | None = None,
        *,
        temperature_c: float | None = None,
        load_percent: float | None = None,
        vibration_mm_s: float | None = None,
        hours_since_maintenance: float | None = None,
        warning_threshold: float = 0.35,
        critical_threshold: float = 0.70,
    ) -> dict[str, Any]:
        """Run real model inference via Pipeline.predict_proba() on Azure PdM channels."""
        pipeline = self._load()

        # Support both direct Azure PdM inputs and legacy sensor DB column names
        v_val = float(volt if volt is not None else (temperature_c if temperature_c is not None else 170.0))
        r_val = float(rotate if rotate is not None else (load_percent * 5.5 if load_percent is not None else 446.0))
        p_val = float(pressure if pressure is not None else 100.0)
        vib_val = float(vibration if vibration is not None else (vibration_mm_s if vibration_mm_s is not None else 40.0))
        age_val = float(age if age is not None else (max(1.0, (hours_since_maintenance or 0.0) / 100.0) if hours_since_maintenance is not None else 10.0))

        features = pd.DataFrame(
            [
                {
                    "volt": v_val,
                    "rotate": r_val,
                    "pressure": p_val,
                    "vibration": vib_val,
                    "age": age_val,
                }
            ]
        )
        prob = float(pipeline.predict_proba(features)[0, 1])
        prob = round(max(0.0, min(1.0, prob)), 4)

        if prob >= critical_threshold:
            risk_level = "critical"
        elif prob >= warning_threshold:
            risk_level = "attention"
        else:
            risk_level = "healthy"

        fault_type = self._classify_dominant_factor(v_val, r_val, p_val, vib_val, age_val, risk_level)
        model_version = "unknown"
        if self.metrics_path.exists():
            model_version = self.get_metrics().get("model_version", "unknown")

        return {
            "failure_probability": prob,
            "risk_level": risk_level,
            "predicted_fault_type": fault_type,
            "model_version": model_version,
        }

    @staticmethod
    def _classify_dominant_factor(
        volt: float,
        rotate: float,
        pressure: float,
        vibration: float,
        age: float,
        risk_level: str,
    ) -> str:
        if risk_level == "healthy":
            return "Normal Operation"
        if volt >= 190.0:
            return "High Voltage Anomaly (comp1/comp2)"
        if rotate <= 370.0:
            return "Low Rotation Speed (comp2)"
        if pressure >= 118.0:
            return "High Pressure Fault (comp3)"
        if vibration >= 48.0:
            return "Excessive Vibration (comp4)"
        if age >= 16.0:
            return "Aging Component Wear"
        return "Multi-Sensor Azure PdM Anomaly"


predictor = FailurePredictor()
