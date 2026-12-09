"""ModelFileStore: models as plain JSON files with an atomically switched ACTIVE pointer.

Layout under ``root``: ``models/<version>/{model.json, calibration.json, importance.json,
manifest.json, run.json}`` and ``models/ACTIVE`` holding the active version. A version
directory is written under a temporary name and renamed into place, and ACTIVE is replaced
with ``os.replace``, so a crash never leaves a half-written model active (D-217).
"""

import json
import os
import re
import shutil
import tempfile
from importlib import resources
from pathlib import Path

from ms_core.domain.risk.features import FEATURE_SCHEMA_VERSION
from ms_core.domain.risk.model import (
    RiskModel,
    calibration_from_dict,
    calibration_to_dict,
    to_json_bytes,
)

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
    def __init__(self, root: Path) -> None:
        self._models = Path(root) / "models"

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

    def load(self, version: str) -> RiskModel:
        return _read_model(self._models / version, version)

    def activate(self, version: str) -> None:
        model = self.load(version)
        if model.calibration.status != "calibrated":
            raise ValueError(f"model {version} is uncalibrated and cannot be activated (D-242)")
        fd, tmp = tempfile.mkstemp(prefix=".ACTIVE.tmp", dir=self._models)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(version + "\n")
        os.replace(tmp, self._models / "ACTIVE")

    def load_active(self) -> RiskModel | None:
        pointer = self._models / "ACTIVE"
        try:
            version = pointer.read_text(encoding="utf-8").strip()
        except OSError, UnicodeDecodeError:
            return None
        if not _VERSION.fullmatch(version):
            return None
        try:
            model = self.load(version)
        except OSError, ValueError, KeyError:
            return None  # dangling or unreadable: the caller falls back to the baseline (D-241)
        if model.schema_version != FEATURE_SCHEMA_VERSION:
            return None  # D-241: the caller falls back to the bundled baseline
        return model

    def load_baseline(self) -> RiskModel:
        return _read_model(resources.files("ms_core") / "baseline", "baseline")

    def list_versions(self) -> list[str]:
        if not self._models.exists():
            return []
        return sorted(p.name for p in self._models.iterdir() if p.is_dir() and p.name[0] != ".")
