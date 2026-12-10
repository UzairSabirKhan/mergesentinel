"""AnalyzeChange returns the full governance report (Plan 03 Task 8; FR5.2, FR5.4, FR12.17,
FR16.1; D-241; SDD AD-1/SQ-2)."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.adapters.memory_registry import InMemoryModelRegistry
from ms_core.adapters.memory_results import InMemoryResultStore
from ms_core.adapters.model_files import ModelFileStore
from ms_core.domain.risk.model import model_version
from ms_core.usecases.analyze_change import AnalysisContext, AnalyzeChange, GovernanceReport
from ms_core.usecases.train_model import TrainingRun, TrainModel
from tests.conftest import GitRepo
from tests.usecases.test_record_merge import history_repo


def feature_branch(repo: GitRepo) -> str:
    repo.git("checkout", "-q", "-b", "feature")
    return repo.commit({"src/api/x.py": "from src.data import y\n\n\ndef g(a):\n    return a\n"},
                       msg="feature", when="2024-07-01T00:00:00+00:00")  # fmt: skip


def setup(repo: GitRepo, tmp_path: Path, retrained: bool):
    history_repo(repo)
    main = repo.git("rev-parse", "--abbrev-ref", "HEAD")
    git = GitCliAdapter(repo.path)
    models = ModelFileStore(tmp_path / "m", InMemoryModelRegistry())
    results = InMemoryResultStore()
    if retrained:
        run = TrainingRun.start("cli", datetime(2026, 12, 10, tzinfo=UTC))
        TrainModel(git, models, window_days=30, results=results).execute(run, lambda: False)
    feature_branch(repo)
    context = AnalysisContext(git=git, models=models, results=results, branch="feature")
    return main, context, results, models


def test_report_has_risk_cdi_quality_after_retrain(git_repo: GitRepo, tmp_path: Path) -> None:
    main, context, results, _ = setup(git_repo, tmp_path, retrained=True)
    report = AnalyzeChange().execute(main, "HEAD", context)
    assert isinstance(report, GovernanceReport)
    assert report.risk is not None and 0 < report.risk.probability < 1
    assert report.risk.model_kind == "baseline"  # too few positives kept the baseline
    assert len(report.risk.contributions) == 3
    assert report.cdi is not None and report.cdi.mode == "limited" and report.cdi.provisional
    assert report.cdi.raw.violations == 1.0  # the denied api -> data edge
    assert report.cdi_unavailable is None
    assert report.quality_category == "low"  # a new high-severity violation (default severity)
    assert report.reviewers == ()
    assert report.summary_status == "unavailable"
    (saved,) = results.reports
    assert (saved.branch, saved.head_sha) == ("feature", report.head)
    assert saved.cdi_value == report.cdi.value
    assert [v.rule_id for v in saved.violations] == ["deny:api->data"]


def test_report_before_retrain_cdi_unavailable(git_repo: GitRepo, tmp_path: Path) -> None:
    main, context, results, _ = setup(git_repo, tmp_path, retrained=False)
    report = AnalyzeChange().execute(main, "HEAD", context)
    assert report.risk is not None and report.risk.model_kind == "baseline"
    assert report.cdi is None
    assert report.cdi_unavailable == "CDI unavailable: run msentinel retrain"
    assert report.quality_category == "low"  # risk and violation bands only
    assert results.reports[0].cdi_value is None


def test_schema_mismatch_uses_baseline_and_flags_retraining(
    git_repo: GitRepo, tmp_path: Path
) -> None:
    main, context, _, models = setup(git_repo, tmp_path, retrained=False)
    old = replace(models.load_baseline(), schema_version="v1")
    old = replace(old, version=model_version(old.booster_json + b" ", old.calibration))
    models.save(old, {})
    models.activate(old.version)
    report = AnalyzeChange().execute(main, "HEAD", context)
    assert report.risk.model_kind == "baseline"
    assert report.risk.retraining_needed is True
    assert report.risk.schema_version == "v2"


def test_no_changes_report_unchanged(git_repo: GitRepo, tmp_path: Path) -> None:
    main, context, results, _ = setup(git_repo, tmp_path, retrained=False)
    git_repo.git("checkout", "-q", main)
    report = AnalyzeChange().execute(main, "HEAD", context)
    assert not report.has_changes
    assert report.risk is None and report.quality_category is None
    assert results.reports == []  # nothing analysed, nothing stored (D-247)
