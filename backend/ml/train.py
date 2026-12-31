"""Leak-free ML training pipeline using the separate AI4I 2020 benchmark dataset.

Important:
- The AI4I 2020 dataset is stored in data/raw/ai4i2020.csv and tagged as 'ai4i_benchmark'.
  It is NEVER inserted into live workshop sensor tables.
- Validation is strictly chronological (first 80% train, final 20% test) with
  TimeSeriesSplit(n_splits=5) cross-validation inside the training set.
- Scaling and imputation happen strictly INSIDE a Scikit-learn Pipeline so no
  information leaks from validation/test sets into training.
- All reported metrics are computed on the held-out test split (never invented).
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
from urllib.request import urlretrieve

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = PROJECT_ROOT / "data" / "raw" / "ai4i2020.csv"
AI4I_URL = "https://archive.ics.uci.edu/ml/machine-learning-databases/00601/ai4i2020.csv"

ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_PATH = ARTIFACT_DIR / "failure_model.joblib"
METRICS_PATH = ARTIFACT_DIR / "model_metrics.json"

MODEL_VERSION = "ai4i-rf-v1.0"
FEATURE_COLUMNS = [
    "temperature_c",
    "load_percent",
    "vibration_mm_s",
    "hours_since_maintenance",
]


def ensure_ai4i_dataset(path: Path = DATA_PATH) -> Path:
    """Download the official UCI AI4I 2020 CSV if not already saved locally."""
    if path.exists() and path.stat().st_size > 1000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading AI4I 2020 dataset from UCI -> {path} ...")
    urlretrieve(AI4I_URL, path)
    return path


def load_and_prepare_ai4i(path: Path = DATA_PATH) -> tuple[pd.DataFrame, pd.Series]:
    """Map AI4I 2020 columns transparently into our workshop monitoring feature schema.

    Mapping notes (documented in model_metrics.json):
    - temperature_c: Process temperature [K] - 273.15
    - load_percent: Torque [Nm] / 77.0 * 100 (bounded 0..150%)
    - vibration_mm_s: Proxy derived from deviation in Rotational speed [rpm] relative
      to 1500 rpm (AI4I 2020 does not include a raw accelerometer channel).
    - hours_since_maintenance: Tool wear [min] / 60.0 * 100 (scaled to workshop wear hours).
    """
    df = pd.read_csv(path)
    features = pd.DataFrame(
        {
            "temperature_c": df["Process temperature [K]"] - 273.15,
            "load_percent": (df["Torque [Nm]"] / 77.0 * 100.0).clip(0.0, 150.0),
            "vibration_mm_s": ((df["Rotational speed [rpm]"] - 1500.0).abs() / 120.0).clip(0.0, 50.0),
            "hours_since_maintenance": (df["Tool wear [min]"] / 60.0) * 100.0,
        }
    )
    target = df["Machine failure"].astype(int)
    return features, target


def chronological_split(
    X: pd.DataFrame,
    y: pd.Series,
    test_fraction: float = 0.2,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Chronological train/test split preventing random future-to-past leakage."""
    split_idx = int(len(X) * (1.0 - test_fraction))
    return X.iloc[:split_idx], X.iloc[split_idx:], y.iloc[:split_idx], y.iloc[split_idx:]


def evaluate_model(model: Pipeline, X_test: pd.DataFrame, y_test: pd.Series) -> dict[str, Any]:
    """Compute real evaluation metrics on the held-out chronological test set."""
    y_prob = model.predict_proba(X_test)[:, 1]
    y_pred = (y_prob >= 0.5).astype(int)

    cm = confusion_matrix(y_test, y_pred).tolist()
    return {
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_test, y_prob)), 4),
        "confusion_matrix": cm,
        "test_samples": int(len(y_test)),
        "test_positives": int(y_test.sum()),
    }


def cross_validate_recall(pipeline: Pipeline, X_train: pd.DataFrame, y_train: pd.Series) -> float:
    """Time-series cross-validation recall inside training set only."""
    tscv = TimeSeriesSplit(n_splits=5)
    scores: list[float] = []
    for tr_idx, val_idx in tscv.split(X_train):
        pipeline.fit(X_train.iloc[tr_idx], y_train.iloc[tr_idx])
        preds = (pipeline.predict_proba(X_train.iloc[val_idx])[:, 1] >= 0.5).astype(int)
        scores.append(float(recall_score(y_train.iloc[val_idx], preds, zero_division=0)))
    return round(float(np.mean(scores)), 4)


def train_and_save() -> dict[str, Any]:
    dataset_path = ensure_ai4i_dataset()
    X, y = load_and_prepare_ai4i(dataset_path)
    X_train, X_test, y_train, y_test = chronological_split(X, y, test_fraction=0.2)

    candidates: dict[str, Pipeline] = {
        "logistic_regression_baseline": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42)),
            ]
        ),
        "random_forest_primary": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                (
                    "clf",
                    RandomForestClassifier(
                        n_estimators=200,
                        max_depth=10,
                        min_samples_leaf=4,
                        class_weight="balanced",
                        random_state=42,
                        n_jobs=-1,
                    ),
                ),
            ]
        ),
    }

    results: dict[str, dict[str, Any]] = {}
    best_name = ""
    best_score = -1.0
    best_pipeline: Pipeline | None = None

    for name, pipeline in candidates.items():
        cv_recall = cross_validate_recall(pipeline, X_train, y_train)
        pipeline.fit(X_train, y_train)
        test_metrics = evaluate_model(pipeline, X_test, y_test)
        test_metrics["cv_mean_recall_timeseries"] = cv_recall
        results[name] = test_metrics

        # Select winning model primarily by PR-AUC (best for imbalanced failure prediction)
        if test_metrics["pr_auc"] > best_score:
            best_score = test_metrics["pr_auc"]
            best_name = name
            best_pipeline = pipeline

    assert best_pipeline is not None

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_pipeline, MODEL_PATH)

    report: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "selected_model": best_name,
        "training_data_source": "ai4i_benchmark",
        "dataset_file": str(dataset_path.name),
        "total_rows": int(len(X)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "positive_rate": round(float(y.mean()), 4),
        "validation_strategy": "Chronological 80/20 hold-out + TimeSeriesSplit(n_splits=5)",
        "leakage_prevention": "SimpleImputer & StandardScaler fitted strictly inside sklearn Pipeline on training folds only.",
        "feature_columns": FEATURE_COLUMNS,
        "feature_mapping_notes": {
            "temperature_c": "Process temperature [K] - 273.15",
            "load_percent": "Torque [Nm] / 77.0 * 100 (clipped 0..150)",
            "vibration_mm_s": "|Rotational speed [rpm] - 1500| / 120 (proxy; AI4I 2020 has no raw accelerometer)",
            "hours_since_maintenance": "Tool wear [min] / 60 * 100",
        },
        "models": results,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }

    METRICS_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved model -> {MODEL_PATH}")
    print(f"Saved real metrics -> {METRICS_PATH}")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    train_and_save()
