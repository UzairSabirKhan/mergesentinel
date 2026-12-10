"""Model files, manifest and atomic activation (D-083, D-109, D-197, D-217, D-241, D-242)."""

from dataclasses import replace
from pathlib import Path

import pytest

from ms_core.adapters.memory_registry import InMemoryModelRegistry
from ms_core.adapters.model_files import ModelFileStore
from ms_core.domain.risk.features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION
from ms_core.domain.risk.manifest import REQUIRED_MANIFEST_FIELDS, build_manifest
from ms_core.domain.risk.model import Calibration, RiskModel, model_version
from ms_core.domain.risk.trainer import ModelTrainer
from ms_core.ports.models import ModelStorePort
from tests.domain.risk.test_trainer import synthetic


@pytest.fixture(scope="module")
def model() -> RiskModel:
    trainer = ModelTrainer()
    val = synthetic(500, 21)
    booster = trainer.train(synthetic(1500, 20), val)
    calibration = trainer.calibrate(booster, val)
    booster_json = bytes(booster.save_raw("json"))
    manifest = build_manifest(
        repositories=[{"url": "https://example.invalid/r", "snapshot_sha": "a" * 40,
                       "snapshot_date": "2026-01-01T00:00:00+00:00", "units_by_kind": {},
                       "single_parent_share": 0.5, "positives_by_confidence": {},
                       "unmapped_fraction": 0.0, "jscpd_failures": 0}],
        window_days=365, t=None, positive_rate={"train": 0.1, "validation": 0.1},
        counts={"train": 1500, "validation": 500},
    )  # fmt: skip
    return RiskModel(
        version=model_version(booster_json, calibration),
        schema_version=FEATURE_SCHEMA_VERSION,
        booster_json=booster_json,
        calibration=calibration,
        importance=trainer.importance(booster, val),
        manifest=manifest,
    )


def test_store_satisfies_port(tmp_path: Path) -> None:
    assert isinstance(ModelFileStore(tmp_path), ModelStorePort)


def test_round_trip_is_byte_identical(tmp_path: Path, model: RiskModel) -> None:
    one, two = ModelFileStore(tmp_path / "one"), ModelFileStore(tmp_path / "two")
    one.save(model, {"seconds": 1.0})
    loaded = one.load(model.version)
    assert loaded == model
    two.save(loaded, {"seconds": 2.0})
    for name in ("model.json", "calibration.json", "importance.json", "manifest.json"):
        a = (tmp_path / "one/models" / model.version / name).read_bytes()
        b = (tmp_path / "two/models" / model.version / name).read_bytes()
        assert a == b, name
    assert one.list_versions() == [model.version]


def test_activate_is_atomic_and_refuses_uncalibrated(tmp_path: Path, model: RiskModel) -> None:
    store = ModelFileStore(tmp_path)
    assert store.load_active() is None
    store.save(model, {})
    store.activate(model.version)
    assert store.load_active() == model
    assert store.active_version() == model.version
    assert not list((tmp_path / "models").glob("*.tmp*"))
    assert not (tmp_path / "models" / "ACTIVE").exists()  # D-267: the registry holds it
    bad = replace(
        model,
        calibration=Calibration(0.0, 0.0, 10, 3, "uncalibrated", "too few validation positives"),
    )
    bad = replace(bad, version=model_version(bad.booster_json, bad.calibration))
    store.save(bad, {})
    with pytest.raises(ValueError, match="uncalibrated"):
        store.activate(bad.version)
    assert store.load_active() == model


def test_schema_mismatch_not_loaded(tmp_path: Path, model: RiskModel) -> None:
    store = ModelFileStore(tmp_path)
    old = replace(model, schema_version="v0")
    store.save(old, {})
    store.activate(old.version)
    assert store.load_active() is None


def test_manifest_has_required_fields(model: RiskModel) -> None:
    assert set(REQUIRED_MANIFEST_FIELDS) <= set(model.manifest)
    assert model.manifest["feature_names"] == list(FEATURE_NAMES)
    assert model.manifest["training_params"]["seed"] == 42
    assert model.manifest["tool_versions"]["xgboost-cpu"] == "3.4.1"
    assert "seconds" not in model.manifest


def test_resaving_the_active_version_never_leaves_it_missing(
    tmp_path: Path, model: RiskModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Final review I2: retraining at the same tip gives the same content-hash version; an
    # interrupt while saving it again must not leave the active version missing.
    store = ModelFileStore(tmp_path)
    store.save(model, {"run": 1})
    store.activate(model.version)

    def interrupted(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("ms_core.adapters.model_files.os.replace", interrupted)
    with pytest.raises(KeyboardInterrupt):
        store.save(model, {"run": 2})
    monkeypatch.undo()
    assert store.load_active() == model
    store.save(model, {"run": 3})
    run = (tmp_path / "models" / model.version / "run.json").read_text(encoding="utf-8")
    assert '"run": 3' in run
    assert store.load_active() == model


@pytest.mark.parametrize("damage", ["missing directory", "garbage pointer"])
def test_dangling_active_pointer_falls_back(tmp_path: Path, model: RiskModel, damage: str) -> None:
    import shutil

    registry = InMemoryModelRegistry()
    store = ModelFileStore(tmp_path, registry)
    store.save(model, {})
    store.activate(model.version)
    if damage == "missing directory":
        shutil.rmtree(tmp_path / "models" / model.version)
    else:
        registry.status = {"../../etc": "active"}
    assert store.load_active() is None  # D-241: the caller falls back to the bundled baseline


def test_registry_records_statuses(tmp_path: Path, model: RiskModel) -> None:
    # Plan 03 Task 6 (SD-3, D-267): saved → training; uncalibrated → uncalibrated with reason;
    # activate → active, the previous active retired; a newer save retires an uncalibrated one.
    registry = InMemoryModelRegistry()
    store = ModelFileStore(tmp_path, registry)
    store.save(model, {})
    assert registry.status == {model.version: "training"}
    bad = replace(
        model,
        calibration=Calibration(0.0, 0.0, 10, 3, "uncalibrated", "too few validation positives"),
    )
    bad = replace(bad, version=model_version(bad.booster_json, bad.calibration))
    store.save(bad, {})
    assert registry.status[bad.version] == "uncalibrated"
    assert registry.reasons[bad.version] == "too few validation positives"
    store.activate(model.version)
    assert registry.active_version() == model.version
    other = replace(model, importance={**model.importance}, manifest={**model.manifest, "x": 1})
    other = replace(other, version="m-" + "0" * 12)
    store.save(other, {})
    assert registry.status[bad.version] == "retired"
    store.activate(other.version)
    assert registry.status[model.version] == "retired"
    assert registry.active_version() == other.version
