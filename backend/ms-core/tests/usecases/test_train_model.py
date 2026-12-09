"""TrainModel (FR14.5–FR14.10; D-180, D-242, D-249, D-251)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.adapters.model_files import ModelFileStore
from ms_core.domain.risk.model import Calibration
from ms_core.domain.risk.trainer import ModelTrainer
from ms_core.usecases.train_model import TrainingRun, TrainModel
from tests.usecases.fixtures import planted_repository

WINDOW = 30


@pytest.fixture(scope="module")
def planted(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("planted") / "repo"
    planted_repository(path)
    return path


def new_run() -> TrainingRun:
    return TrainingRun.start("cli", datetime(2026, 12, 9, tzinfo=UTC))


def train(repo: Path, store_root: Path, cancelled=lambda: False, tip: str = "HEAD"):
    git = GitCliAdapter(repo)
    store = ModelFileStore(store_root)
    result = TrainModel(git, store, window_days=WINDOW).execute(new_run(), cancelled, tip)
    return result, store


def test_train_model_succeeds_and_activates(planted: Path, tmp_path: Path) -> None:
    result, store = train(planted, tmp_path)
    run = result.run
    assert (run.status, run.reason) == ("succeeded", None)
    assert run.model_version is not None
    active = store.load_active()
    assert active is not None and active.version == run.model_version
    assert active.calibration.status == "calibrated"
    assert run.positives >= 40
    assert run.training_changes > 0
    assert len(result.rows) >= 300
    manifest_repo = active.manifest["repositories"][0]
    assert manifest_repo["units_by_kind"]["single"] == 320


@pytest.fixture(scope="module")
def total_checks(planted: Path, tmp_path_factory: pytest.TempPathFactory) -> int:
    calls = {"n": 0}

    def counting() -> bool:
        calls["n"] += 1
        return False

    train(planted, tmp_path_factory.mktemp("count"), counting)
    return calls["n"]


@pytest.mark.parametrize("where", ["labelling", "replay", "before_save"])
def test_cancelled_at_each_checkpoint_saves_nothing(
    planted: Path, tmp_path: Path, where: str, total_checks: int
) -> None:
    total = total_checks
    stop_at = {"labelling": 1, "replay": total - 50, "before_save": total}[where]
    calls = {"n": 0}

    def cancelled() -> bool:
        calls["n"] += 1
        return calls["n"] >= stop_at

    result, store = train(planted, tmp_path / "store", cancelled)
    assert (result.run.status, result.run.reason) == ("failed", "cancelled")
    assert store.list_versions() == []
    assert store.load_active() is None


def test_failed_training_keeps_current_model(planted: Path, tmp_path: Path) -> None:
    first, store = train(planted, tmp_path)
    result, _ = train(planted, tmp_path, tip="no-such-revision")
    assert result.run.status == "failed"
    assert result.run.reason
    assert store.load_active().version == first.run.model_version


def test_empty_history_insufficient(tmp_path: Path) -> None:
    repo = tmp_path / "small"
    planted_repository(repo, rounds=3)
    result, store = train(repo, tmp_path / "store")
    assert result.run.status == "failed"
    assert result.run.reason.startswith("insufficient history")
    assert store.load_active() is None


def test_uncalibrated_model_saved_not_activated(
    planted: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def uncalibrated(self, booster, rows):
        return Calibration(-1.0, 0.0, len(rows), 12, "uncalibrated", "slope A <= 0")

    monkeypatch.setattr(ModelTrainer, "calibrate", uncalibrated)
    result, store = train(planted, tmp_path)
    assert result.run.status == "succeeded"
    assert "uncalibrated" in result.run.reason
    assert store.list_versions() == [result.run.model_version]
    assert store.load_active() is None
