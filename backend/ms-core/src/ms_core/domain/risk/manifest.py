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


def repository_section(
    url: str,
    units: list,
    labels: dict,
    rows: list,
    unmapped_lines: int,
    blamed_lines: int,
    jscpd_failures: int,
) -> dict:
    """One repository's part of the manifest (D-109)."""
    kinds: dict[str, int] = {}
    for unit in units:
        kinds[unit.kind] = kinds.get(unit.kind, 0) + 1
    confidence: dict[str, int] = {"high": 0, "low": 0}
    for row in rows:
        if row.label:
            confidence[row.confidence] = confidence.get(row.confidence, 0) + 1
    single = kinds.get("squash", 0) + kinds.get("single", 0)
    return {
        "url": url,
        "snapshot_sha": units[-1].sha if units else None,
        "snapshot_date": units[-1].merged_at.isoformat() if units else None,
        "units_by_kind": dict(sorted(kinds.items())),
        "single_parent_share": round(single / len(units), 6) if units else 0.0,
        "rows": len(rows),
        "positives_by_confidence": confidence,
        "unmapped_fraction": round(unmapped_lines / blamed_lines, 6) if blamed_lines else 0.0,
        "jscpd_failures": jscpd_failures,
    }
