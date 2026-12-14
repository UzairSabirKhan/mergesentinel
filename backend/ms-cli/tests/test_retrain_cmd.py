"""msentinel retrain (Plan 03 Task 9; FR14.4–FR14.10, FR16.7, FR16.8; D-180, D-263)."""

import re
import sqlite3
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ms_cli.main import main
from tests.conftest import Repo


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(["retrain", *argv])
    out, err = capsys.readouterr()
    return code, out, err


@pytest.mark.atc("ATC-46")
def test_retrain_prints_summary_and_exit0(work: Repo, capsys) -> None:
    code, out, _ = run(capsys)
    assert code == 0
    assert re.search(
        r"^Retrained on origin/main \([0-9a-f]{7}\): 1 integration commits$", out, re.M
    )
    assert "Model in use: baseline" in out
    assert re.search(
        r"^Labelled positives: \d+ \(minimum 30 training / 10 validation\)$", out, re.M
    )
    assert re.search(r"^Calibration: calibrated \(bundled baseline\)$", out, re.M)
    assert re.search(r"^Model age: \d+ days?$", out, re.M)
    assert "Merges recorded: 1 new, 1 in history" in out
    assert re.search(
        r"^Degradation \(30 days\): insufficient history \([01] of 30 merges with measured "
        r"changes\)$",
        out,
        re.M,
    )
    assert "Erosion (30 days): insufficient history (1 of 30 merges)" in out


def test_retrain_too_few_positives_exit0(work: Repo, capsys) -> None:
    code, out, _ = run(capsys)
    assert code == 0
    assert "baseline kept:" in out
    db = sqlite3.connect(work.path / ".git" / "mergesentinel" / "results.db")
    assert db.execute("SELECT status, model_type, trigger_type FROM training_runs").fetchall() == [
        ("succeeded", "baseline", "cli")
    ]


def test_retrain_twice_adds_nothing(work: Repo, capsys) -> None:
    run(capsys)
    code, out, _ = run(capsys)
    assert code == 0
    assert "Merges recorded: 0 new, 1 in history" in out


def test_retrain_shallow_exit2(work: Repo, tmp_path: Path, capsys, monkeypatch) -> None:
    shallow = tmp_path / "shallow"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", f"file://{work.path}", str(shallow)], check=True
    )
    monkeypatch.chdir(shallow)
    code, out, err = run(capsys)
    assert (code, out) == (2, "")
    assert "shallow" in err


def test_retrain_model_dir_override(work: Repo, capsys, tmp_path: Path) -> None:
    code, _, _ = run(capsys, "--model-dir", str(tmp_path / "elsewhere"))
    assert code == 0
    assert (tmp_path / "elsewhere" / "results.db").exists()


def test_degradation_line() -> None:
    """The state is the latest merge's, dated, so an old one does not pass for this month's
    (final review M4); the minimum counts merges with measured changes (C1)."""
    from ms_core.domain.debt.cdi import CdiDeltas
    from ms_core.ports.results import MergeRecord

    from ms_cli.retrain_cmd import degradation_line

    t0 = datetime(2024, 3, 1, tzinfo=UTC)
    zero, one = CdiDeltas(0, 0, 0, 0), CdiDeltas(1, 0, 0, 0)

    def merges(n: int, state: str | None) -> list[MergeRecord]:
        return [MergeRecord(f"m{i}", "p", t0 + timedelta(days=i), one if i % 2 else zero,
                            state if i == n - 1 else None) for i in range(n)]  # fmt: skip

    assert degradation_line(merges(80, "sudden_degradation_event")) == (
        "Degradation (30 days to 2024-05-19): Sudden Degradation Event"
    )
    assert degradation_line(merges(80, "gradually_degrading")).endswith(": Gradually Degrading")
    assert degradation_line(merges(24, None)) == (
        "Degradation (30 days): insufficient history (12 of 30 merges with measured changes)"
    )
    assert degradation_line([]) == (
        "Degradation (30 days): insufficient history (0 of 30 merges with measured changes)"
    )


def test_erosion_lines() -> None:
    from ms_core.ports.results import ErosionState

    from ms_cli.retrain_cmd import erosion_lines

    states = [
        ErosionState("api", "data", "30d", 3, 5, "eroding", "m"),
        ErosionState("api", "data", "7d", 1, 5, "eroding", "m"),
        ErosionState("service", "api", "30d", -1, 0, "recovering", "m"),
        ErosionState("ui", "data", "30d", 1, 2, "eroding", "m"),
    ]
    assert erosion_lines(states, 40) == [
        "Eroding: api -> data (+3 edges, 5 open)",
        "Eroding: ui -> data (+1 edges, 2 open)",
    ]
    assert erosion_lines(states[2:3], 40) == ["Erosion (30 days): no eroding layer pairs"]
    assert erosion_lines([], 12) == ["Erosion (30 days): insufficient history (12 of 30 merges)"]
