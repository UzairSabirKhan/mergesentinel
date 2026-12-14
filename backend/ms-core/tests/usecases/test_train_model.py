"""TrainModel (FR14.5–FR14.10; D-180, D-242, D-249, D-251)."""

import re
import shutil
import subprocess
import sys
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


@pytest.mark.atc("ATC-37")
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


@pytest.mark.atc("ATC-36")
def test_failed_training_keeps_current_model(planted: Path, tmp_path: Path) -> None:
    first, store = train(planted, tmp_path)
    result, _ = train(planted, tmp_path, tip="no-such-revision")
    assert result.run.status == "failed"
    assert result.run.reason
    assert store.load_active().version == first.run.model_version


@pytest.mark.atc("ATC-33")
def test_too_few_positives_keeps_baseline_and_succeeds(tmp_path: Path) -> None:
    # Plan 03 spec §10 (Uzair): too few positives is a Succeeded run that keeps the baseline and
    # records the counts against the minimum (FR14.6); msentinel retrain exits 0.
    repo = tmp_path / "small"
    planted_repository(repo, rounds=3)
    result, store = train(repo, tmp_path / "store")
    assert result.run.status == "succeeded"
    assert result.run.model_type == "baseline"
    assert re.fullmatch(
        r"baseline kept: \d+ training / \d+ validation positives \(minimum 30 / 10\)",
        result.run.reason,
    )
    assert store.load_active() is None
    assert store.list_versions() == []


def test_uncalibrated_model_saved_not_activated(
    planted: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def uncalibrated(self, booster, rows):
        return Calibration(-1.0, 0.0, len(rows), 12, "uncalibrated", "slope A <= 0")

    monkeypatch.setattr(ModelTrainer, "calibrate", uncalibrated)
    result, store = train(planted, tmp_path)
    assert result.run.status == "succeeded"
    assert "uncalibrated" in result.run.reason
    assert result.run.model_type == "baseline"  # the model in use after the run (SDD 3.27)
    assert store.list_versions() == [result.run.model_version]
    assert store.load_active() is None


TRAIN_HARNESS = """
import os, sys
from datetime import UTC, datetime
def hook(event, args):
    if event.startswith("socket."):
        sys.stderr.write(f"NETWORK EVENT: {event}\\n")
        sys.stderr.flush()
        os._exit(99)
sys.addaudithook(hook)
if sys.argv[1] == "--probe-socket":
    import socket
    socket.socket()
from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.adapters.model_files import ModelFileStore
from ms_core.usecases.train_model import TrainModel, TrainingRun
run = TrainingRun.start("cli", datetime(2026, 12, 9, tzinfo=UTC))
store = ModelFileStore(sys.argv[2])
result = TrainModel(GitCliAdapter(sys.argv[1]), store, window_days=30).execute(
    run, lambda: False, "HEAD"
)
print(result.run.status, result.run.reason)
"""


def _guarded(*argv: str) -> list[str]:
    command = [sys.executable, "-c", TRAIN_HARNESS, *argv]
    if (
        shutil.which("unshare")
        and subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode == 0
    ):
        command = ["unshare", "-rn", *command]  # also covers child processes (git, jscpd)
    return command


def test_training_opens_no_socket(planted: Path, tmp_path: Path) -> None:
    # Final review I3 (design §5.5): the runtime guard must reach training, jscpd included.
    probe = subprocess.run(
        _guarded("--probe-socket", str(tmp_path)), capture_output=True, text=True
    )
    assert probe.returncode == 99 and "NETWORK EVENT: socket." in probe.stderr
    proc = subprocess.run(
        _guarded(str(planted), str(tmp_path / "store")), capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    assert "NETWORK EVENT" not in proc.stderr
    assert proc.stdout.strip() == "succeeded None"
