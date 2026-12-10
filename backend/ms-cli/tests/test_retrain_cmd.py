"""msentinel retrain (Plan 03 Task 9; FR14.4–FR14.10, FR16.7, FR16.8; D-180, D-263)."""

import re
import sqlite3
import subprocess
from pathlib import Path

import pytest

from ms_cli.main import main
from tests.conftest import Repo


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(["retrain", *argv])
    out, err = capsys.readouterr()
    return code, out, err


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
