"""Real-only ML inference loader.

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
    """Loads the trained pipeline and predicts machine failure probability."""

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
        temperature_c: float,
        load_percent: float,
        vibration_mm_s: float,
        hours_since_maintenance: float,
        warning_threshold: float = 0.35,
        critical_threshold: float = 0.70,
    ) -> dict[str, Any]:
        """Run real model inference via Pipeline.predict_proba()."""
        pipeline = self._load()
        features = pd.DataFrame(
            [
                {
                    "temperature_c": float(temperature_c),
                    "load_percent": float(load_percent),
                    "vibration_mm_s": float(vibration_mm_s),
                    "hours_since_maintenance": float(hours_since_maintenance),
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

        fault_type = self._classify_dominant_factor(
            temperature_c, load_percent, vibration_mm_s, hours_since_maintenance, risk_level
        )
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
        temperature_c: float,
        load_percent: float,
        vibration_mm_s: float,
        hours_since_maintenance: float,
        risk_level: str,
    ) -> str:
        """Human-readable label describing the strongest elevated sensor reading."""
        if risk_level == "healthy":
            return "Normal Operation"
        if temperature_c >= 80.0 and load_percent >= 85.0:
            return "Overload / Thermal Stress"
        if temperature_c >= 80.0:
            return "Thermal / Cooling Risk"
        if vibration_mm_s >= 5.0:
            return "Bearing / Vibration Risk"
        if load_percent >= 85.0:
            return "Excessive Load"
        if hours_since_maintenance >= 250.0:
            return "Tool / Component Wear"
        return "Multi-Sensor Anomaly"


predictor = FailurePredictor()
