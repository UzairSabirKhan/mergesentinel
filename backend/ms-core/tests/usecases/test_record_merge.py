"""Recording merge history during training (Plan 03 Task 7; D-248, D-263, D-264, FR13.1, FR13.2;
SDD AD-10, SQ-12)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

import ms_core.domain.debt.cdi as cdi
from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.adapters.memory_results import InMemoryResultStore
from ms_core.adapters.model_files import ModelFileStore
from ms_core.domain.config import Config
from ms_core.domain.risk.trainer import ModelTrainer
from ms_core.ports.results import ViolationEdge
from ms_core.usecases.train_model import TrainingRun, TrainModel
from tests.conftest import GitRepo

CONFIG = "policies:\n  - policies/architecture.apl\n"
POLICY = 'layer api = "src/api/**"\nlayer data = "src/data/**"\ndeny api -> data\n'


def _store(tmp_path: Path) -> InMemoryResultStore:
    # The SQLite adapter lives in ms-cli; core tests use the core's in-memory store.
    return InMemoryResultStore()


def history_repo(repo: GitRepo) -> list[str]:
    """c0 base · c1 introduces a denied edge · c2 bot · c3 docs only · c4 resolves the edge."""
    shas = [
        repo.commit(
            {"ms-config.yaml": CONFIG, "policies/architecture.apl": POLICY,
             "src/api/x.py": "x = 1\n", "src/data/y.py": "y = 1\n"},
            msg="init", when="2024-01-01T00:00:00+00:00",
        ),
        repo.commit({"src/api/x.py": "from src.data import y\n"}, msg="use data",
                    when="2024-02-01T00:00:00+00:00"),
        repo.commit({"requirements.txt": "x==2\n"}, msg="bump x",
                    author="dependabot[bot] <bot@example.com>", when="2024-03-01T00:00:00+00:00"),
        repo.commit({"docs/a.md": "hello\n"}, msg="docs", when="2024-04-01T00:00:00+00:00"),
        repo.commit({"src/api/x.py": "x = 2\n"}, msg="drop data import",
                    when="2024-05-01T00:00:00+00:00"),
    ]  # fmt: skip
    return shas


def retrain(repo: GitRepo, tmp_path: Path, results):
    git = GitCliAdapter(repo.path)
    run = TrainingRun.start("cli", datetime(2026, 12, 10, tzinfo=UTC))
    trainer = TrainModel(git, ModelFileStore(tmp_path / "models"), window_days=30, results=results)
    return trainer.execute(run, lambda: False, "HEAD")


@pytest.mark.atc("ATC-24")
def test_retrain_records_every_first_parent_unit(git_repo: GitRepo, tmp_path: Path) -> None:
    shas = history_repo(git_repo)
    results = _store(tmp_path)
    result = retrain(git_repo, tmp_path, results)
    assert [m.sha for m in results.history()] == shas  # bot and docs-only commits included
    assert result.history.merges_recorded == 5
    assert results.find_merge(shas[3]).deltas == cdi.CdiDeltas(0.0, 0.0, 0.0, 0.0)


def test_lines_changed_recorded_for_analysed_files(git_repo: GitRepo, tmp_path: Path) -> None:
    """Lines added + deleted in analysed files, the size the degradation check adjusts for
    (pre-demo design §1)."""
    shas = history_repo(git_repo)
    results = _store(tmp_path)
    retrain(git_repo, tmp_path, results)
    lines = {m.sha: m.lines_changed for m in results.history()}
    assert lines[shas[1]] == 2  # src/api/x.py: one line replaced
    assert lines[shas[2]] == 0  # requirements.txt only (bot)
    assert lines[shas[3]] == 0  # docs only


def test_bot_merge_measured_on_analysed_files_only(git_repo: GitRepo, tmp_path: Path) -> None:
    """A bot rebuilding a generated bundle changes no analysed file, so its deltas are zero, as
    for a human merge (D-165 filter; whole-codebase review #5)."""
    history_repo(git_repo)
    bundle = "function f(a) { if (a) { return 1 } else if (a > 2) { return 2 } return 3 }\n"
    bot = git_repo.commit(
        {"dist/index.js": bundle, "src/api/x.py": "x = 2\n"}, msg="build",
        author="github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>",
        when="2024-06-01T00:00:00+00:00",
    )  # fmt: skip
    results = _store(tmp_path)
    retrain(git_repo, tmp_path, results)
    assert results.find_merge(bot).deltas == cdi.CdiDeltas(0.0, 0.0, 0.0, 0.0)


@pytest.mark.atc("ATC-25")
def test_ledger_introduces_and_resolves_edges(git_repo: GitRepo, tmp_path: Path) -> None:
    shas = history_repo(git_repo)
    results = _store(tmp_path)
    retrain(git_repo, tmp_path, results)
    severity = Config().default_deny_severity
    assert results.edges() == [
        ViolationEdge(
            "deny:api->data", "src/api/x.py", "src/data/y.py", "api", "data", severity,
            introduced=shas[1], resolved=shas[4],
        )
    ]  # fmt: skip
    assert results.find_merge(shas[1]).deltas.violations == 1.0


def test_second_retrain_adds_nothing(git_repo: GitRepo, tmp_path: Path) -> None:
    history_repo(git_repo)
    results = _store(tmp_path)
    retrain(git_repo, tmp_path, results)
    first = (results.history(), results.edges(), results.cdi_history())
    result = retrain(git_repo, tmp_path, results)
    assert (results.history(), results.edges(), results.cdi_history()) == first
    assert result.history.merges_recorded == 0


def test_parameters_frozen_after_reference(
    git_repo: GitRepo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cdi, "REFERENCE_MERGES", 3)
    history_repo(git_repo)
    results = _store(tmp_path)
    retrain(git_repo, tmp_path, results)
    pid, params = results.current_cdi_parameters()
    assert params.reference_merges == 3
    git_repo.commit({"src/data/z.py": "def f(a):\n    return a if a else 0\n"},
                    when="2024-06-01T00:00:00+00:00")  # fmt: skip
    retrain(git_repo, tmp_path, results)
    assert results.current_cdi_parameters() == (pid, params)  # frozen once 3 merges were used
    assert len(results.cdi_history()) == 6


def test_parameters_recomputed_while_short(
    git_repo: GitRepo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cdi, "REFERENCE_MERGES", 6)
    history_repo(git_repo)
    results = _store(tmp_path)
    retrain(git_repo, tmp_path, results)
    pid, params = results.current_cdi_parameters()
    assert params.reference_merges == 5
    git_repo.commit({"src/data/z.py": "z = 1\n"}, when="2024-06-01T00:00:00+00:00")
    retrain(git_repo, tmp_path, results)
    new_pid, new_params = results.current_cdi_parameters()
    assert new_pid != pid and new_params.reference_merges == 6


def test_history_kept_when_training_fails_after_replay(
    git_repo: GitRepo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history_repo(git_repo)

    def broken(self, train, validation):
        raise RuntimeError("disk full")

    monkeypatch.setattr(ModelTrainer, "train", broken)
    results = _store(tmp_path)
    result = retrain(git_repo, tmp_path, results)
    assert result.run.status == "failed"
    assert len(results.history()) == 5
    assert len(results.cdi_history()) == 5
    assert results.runs[-1].status == "failed"


def test_history_recorded_when_too_few_positives(git_repo: GitRepo, tmp_path: Path) -> None:
    history_repo(git_repo)
    results = _store(tmp_path)
    result = retrain(git_repo, tmp_path, results)
    assert (result.run.status, result.run.model_type) == ("succeeded", "baseline")
    assert len(results.cdi_history()) == 5
    assert results.runs[-1].status == "succeeded"
