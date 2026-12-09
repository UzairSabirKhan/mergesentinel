"""Training manifest (D-109): everything needed to reproduce and audit a model.

Timings are deliberately absent; they go to run.json so model files stay byte-identical.
"""

import importlib.metadata
import subprocess

from ms_core.domain.debt.measure import jscpd_binary
from ms_core.domain.risk.features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION
from ms_core.domain.risk.model import (
    EARLY_STOPPING_ROUNDS,
    MAX_ROUNDS,
    MIN_TRAIN_POSITIVES,
    MIN_VALIDATION_POSITIVES,
    SMOTE_SEED,
    TRAINING_PARAMS,
)

REQUIRED_MANIFEST_FIELDS = (
    "repositories",
    "window_days",
    "t",
    "schema_version",
    "feature_names",
    "training_params",
    "max_rounds",
    "early_stopping_rounds",
    "smote_seed",
    "minimum_positives",
    "positive_rate",
    "counts",
    "tool_versions",
)
_LIBRARIES = (
    "xgboost-cpu",
    "numpy",
    "scipy",
    "scikit-learn",
    "imbalanced-learn",
    "lizard",
    "jscpd",
)


def _command_version(command: list[str]) -> str:
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=30, check=True)
        return out.stdout.strip().splitlines()[0]
    except OSError, subprocess.SubprocessError, IndexError:
        return "unknown"


def tool_versions() -> dict[str, str]:
    versions = {}
    for name in _LIBRARIES:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = "missing"
    binary = jscpd_binary()
    versions["jscpd-binary"] = _command_version([str(binary), "--version"]) if binary else "missing"
    versions["git"] = _command_version(["git", "--version"])
    return versions


def build_manifest(
    repositories: list[dict],
    window_days: int,
    t: str | None,
    positive_rate: dict[str, float],
    counts: dict[str, int],
) -> dict:
    """Per-repository sections (URL, snapshot SHA and date, units by kind, single-parent share,
    positives by confidence, unmapped fraction, jscpd failures) plus the shared settings."""
    return {
        "repositories": repositories,
        "window_days": window_days,
        "t": t,
        "schema_version": FEATURE_SCHEMA_VERSION,
        "feature_names": list(FEATURE_NAMES),
        "training_params": dict(TRAINING_PARAMS),
        "max_rounds": MAX_ROUNDS,
        "early_stopping_rounds": EARLY_STOPPING_ROUNDS,
        "smote_seed": SMOTE_SEED,
        "minimum_positives": {"train": MIN_TRAIN_POSITIVES, "validation": MIN_VALIDATION_POSITIVES},
        "positive_rate": positive_rate,
        "counts": counts,
        "tool_versions": tool_versions(),
    }
