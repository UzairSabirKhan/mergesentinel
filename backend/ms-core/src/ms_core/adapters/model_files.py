"""ModelFileStore: models as plain JSON files; which version is active lives in a registry.

Layout under ``root``: ``models/<version>/{model.json, calibration.json, importance.json,
manifest.json, run.json}``. A version directory is written under a temporary name and renamed
into place, so a crash never leaves a half-written model (D-217). The active version and every
model's status are kept by a ModelRegistry: in the CLI the ``risk_models`` table, switched in one
transaction (D-267). There is no ACTIVE file.
"""

import json
import os
import re
import shutil
import tempfile
from importlib import resources
from pathlib import Path

from ms_core.adapters.memory_registry import InMemoryModelRegistry
from ms_core.domain.risk.features import FEATURE_SCHEMA_VERSION
from ms_core.domain.risk.model import (
    RiskModel,
    calibration_from_dict,
    calibration_to_dict,
    to_json_bytes,
)
from ms_core.ports.models import ModelRegistry

_VERSION = re.compile(r"m-[0-9a-f]{12}")  # model_version(): never a path
_FILES = ("model.json", "calibration.json", "importance.json", "manifest.json")


def _read_model(directory, version: str) -> RiskModel:
    def text(name: str) -> str:
        return (directory / name).read_text(encoding="utf-8")

    manifest = json.loads(text("manifest.json"))
    return RiskModel(
        version=version,
        schema_version=manifest["schema_version"],
        booster_json=(directory / "model.json").read_bytes(),
        calibration=calibration_from_dict(json.loads(text("calibration.json"))),
        importance=json.loads(text("importance.json")),
        manifest=manifest,
    )


class ModelFileStore:
    def __init__(self, root: Path, registry: ModelRegistry | None = None) -> None:
        self._models = Path(root) / "models"
        self._registry = registry if registry is not None else InMemoryModelRegistry()

    def _record(self, model: RiskModel) -> None:
        calibrated = model.calibration.status == "calibrated"
        directory = f"models/{model.version}"
        self._registry.record_model(
            model,
            "training" if calibrated else "uncalibrated",
            None if calibrated else model.calibration.reason,
            f"{directory}/model.json",
            f"{directory}/calibration.json" if calibrated else None,
        )

    def save(self, model: RiskModel, run_info: dict) -> None:
        self._models.mkdir(parents=True, exist_ok=True)
        target = self._models / model.version
        if target.exists():
            # Same content hash, same model files: never remove a directory ACTIVE may name
            # (final review I2). Only the run record is new.
            fd, tmp = tempfile.mkstemp(prefix=".run.tmp", dir=target)
            with os.fdopen(fd, "wb") as handle:
                handle.write(to_json_bytes(run_info))
            try:
                os.replace(tmp, target / "run.json")
            finally:
                Path(tmp).unlink(missing_ok=True)
            self._record(model)
            return
        staging = Path(tempfile.mkdtemp(prefix=f".{model.version}.tmp", dir=self._models))
        try:
            manifest = {**model.manifest, "schema_version": model.schema_version}
            (staging / "model.json").write_bytes(model.booster_json)
            (staging / "calibration.json").write_bytes(
                to_json_bytes(calibration_to_dict(model.calibration))
            )
            (staging / "importance.json").write_bytes(to_json_bytes(model.importance))
            (staging / "manifest.json").write_bytes(to_json_bytes(manifest))
            (staging / "run.json").write_bytes(to_json_bytes(run_info))
            os.replace(staging, target)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        self._record(model)

    def load(self, version: str) -> RiskModel:
        return _read_model(self._models / version, version)

    def activate(self, version: str) -> None:
        model = self.load(version)
        if model.calibration.status != "calibrated":
            raise ValueError(f"model {version} is uncalibrated and cannot be activated (D-242)")
        self._registry.set_active(version)

    def active_version(self) -> str | None:
        return self._registry.active_version()

    def load_active(self) -> RiskModel | None:
        version = self._registry.active_version()
        if version is None or not _VERSION.fullmatch(version):
            return None
        try:
            model = self.load(version)
        except OSError, ValueError, KeyError:
            return None  # missing or unreadable: the caller falls back to the baseline (D-241)
        if model.schema_version != FEATURE_SCHEMA_VERSION:
            return None  # D-241: the caller falls back to the bundled baseline
        return model

    def load_baseline(self) -> RiskModel:
        return _read_model(resources.files("ms_core") / "baseline", "baseline")

    def list_versions(self) -> list[str]:
        if not self._models.exists():
            return []
        return sorted(p.name for p in self._models.iterdir() if p.is_dir() and p.name[0] != ".")
