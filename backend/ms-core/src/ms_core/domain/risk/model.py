"""Model settings and calibration (design §5.7; D-133, D-242, D-253)."""

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from typing import Literal

# Fixed before any data was seen (Uzair's choice (a), 2026-12-08). Never tuned on results.
TRAINING_PARAMS: dict[str, object] = {
    "objective": "binary:logistic",
    "eval_metric": "logloss",
    "booster": "gbtree",
    "tree_method": "hist",
    "max_depth": 4,
    "eta": 0.05,
    "min_child_weight": 5,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "lambda": 1.0,
    "seed": 42,
    "nthread": 1,
}
MAX_ROUNDS = 1000
EARLY_STOPPING_ROUNDS = 50
SMOTE_SEED = 42
MIN_TRAIN_POSITIVES = 30
MIN_VALIDATION_POSITIVES = 10


@dataclass(frozen=True)
class Calibration:
    """Platt scaling: P(y=1 | margin) = σ(a·margin + b) (D-253)."""

    a: float
    b: float
    n: int
    positives: int
    status: Literal["calibrated", "uncalibrated"]
    reason: str | None

    def probability(self, margin: float) -> float:
        z = self.a * margin + self.b
        if z >= 0:
            return 1.0 / (1.0 + math.exp(-z))
        e = math.exp(z)
        return e / (1.0 + e)


@dataclass(frozen=True)
class RiskModel:
    """A trained model: XGBoost JSON, Platt calibration, importance, manifest (D-083, D-197)."""

    version: str
    schema_version: str
    booster_json: bytes
    calibration: Calibration
    importance: dict[str, float]
    manifest: dict


def to_json_bytes(value: object) -> bytes:
    """Canonical JSON (sorted keys, 2-space indent, trailing newline) for byte-identical files."""
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def calibration_to_dict(calibration: Calibration) -> dict:
    return asdict(calibration)


def calibration_from_dict(data: dict) -> Calibration:
    return Calibration(**data)


def model_version(booster_json: bytes, calibration: Calibration) -> str:
    """Content-derived version: identical training gives the identical version (REL-5)."""
    digest = hashlib.sha256(booster_json + to_json_bytes(calibration_to_dict(calibration)))
    return "m-" + digest.hexdigest()[:12]
