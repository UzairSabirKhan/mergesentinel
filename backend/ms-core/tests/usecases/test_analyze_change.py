"""AnalyzeChange returns the full governance report (Plan 03 Task 8; FR5.2, FR5.4, FR12.17,
FR16.1; D-241; SDD AD-1/SQ-2)."""

import json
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


class FakeRuleRunner:
    """Records what the port receives; reports one new edge finding."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int, list[str], dict]] = []

    def run(self, rule, input_dir: Path, timeout_s: int):
        from ms_core.domain.policy.custom import Finding, RuleResult

        head = json.loads((input_dir / "head.json").read_text())
        self.calls.append((rule.path, timeout_s, sorted(p.name for p in input_dir.iterdir()), head))
        finding = Finding(
            "edge", ("src/api/x.py", "src/data/y.py"), "api reads data", "src/api/x.py", 1
        )
        return RuleResult("completed", (), (finding,), None)


def test_custom_rules_run_through_port(git_repo: GitRepo) -> None:
    config = (
        "policies:\n  - policies/architecture.apl\ncustom_rules:\n  - rules/edge.py\n"
        "  - rules/missing.py\n  - rules/broken.py\nrules:\n  custom_rule_timeout_seconds: 4\n"
    )
    git_repo.commit({
        "ms-config.yaml": config,
        "policies/architecture.apl": 'layer api = "src/api/**"\nlayer data = "src/data/**"\n',
        "rules/edge.py": 'RULE_ID = "EDGE"\nSEVERITY = "low"\n\ndef check(graph):\n    return []\n',
        "rules/broken.py": "def check(graph):\n    return []\n",
        "src/data/y.py": "",
    }, msg="init")  # fmt: skip
    main = git_repo.git("rev-parse", "--abbrev-ref", "HEAD")
    git_repo.git("checkout", "-q", "-b", "feature")
    git_repo.commit({"src/api/x.py": "from src.data import y\n"}, msg="feature")
    runner = FakeRuleRunner()
    context = AnalysisContext(git=GitCliAdapter(git_repo.path), rule_runner=runner)
    report = AnalyzeChange().execute(main, "HEAD", context)
    assert [(c[0], c[1], c[2]) for c in runner.calls] == [
        ("rules/edge.py", 4, ["base.json", "head.json", "rule.py"])
    ]
    assert ["src/api/x.py", "src/data/y.py"] in runner.calls[0][3]["edges"]
    assert runner.calls[0][3]["layers"]["src/api/x.py"] == "api"
    outcomes = {o.path: (o.rule_id, o.result.status) for o in report.custom_rule_results}
    assert outcomes == {
        "rules/edge.py": ("EDGE", "completed"),
        "rules/missing.py": (None, "failed"),
        "rules/broken.py": (None, "failed"),
    }
    errors = {o.path: o.result.error for o in report.custom_rule_results}
    assert errors["rules/missing.py"] == "file not found at the merge base"
    assert "RULE_ID" in errors["rules/broken.py"]
    custom = [v for v in report.new_violations if v.rule_id.startswith("custom:")]
    assert [(v.rule_id, v.severity, v.message) for v in custom] == [
        ("custom:EDGE", "low", "api reads data")
    ]


def test_custom_rules_skipped_without_runner(git_repo: GitRepo) -> None:
    rule = 'RULE_ID = "E"\ndef check(g):\n    return []\n'
    git_repo.commit({"ms-config.yaml": "custom_rules:\n  - rules/edge.py\n", "rules/edge.py": rule},
                    msg="i")  # fmt: skip
    main = git_repo.git("rev-parse", "--abbrev-ref", "HEAD")
    git_repo.git("checkout", "-q", "-b", "feature")
    git_repo.commit({"a.py": ""}, msg="f")
    report = AnalyzeChange().execute(
        main, "HEAD", AnalysisContext(git=GitCliAdapter(git_repo.path))
    )
    assert report.custom_rule_results == ()


def test_quality_reference_excludes_merges_without_measured_change() -> None:
    from datetime import timedelta

    from ms_core.domain.debt.cdi import CdiDeltas
    from ms_core.ports.results import MergeRecord
    from ms_core.usecases.analyze_change import reference_cdis
    from ms_core.usecases.record_merge import HistoryRecorder

    store = InMemoryResultStore()
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    for i in range(40):
        deltas = CdiDeltas(float(i % 4), 0.0, 0.0, 0.0)  # every 4th merge changes nothing
        store.save_merge(MergeRecord(f"m{i:02}", "p", t0 + timedelta(days=i), deltas), [], [])
    HistoryRecorder(None, store).finish()  # type: ignore[arg-type]
    changed = {m.sha for m in store.history() if m.deltas.complexity}
    assert len(reference_cdis(store)) == len(changed) == 30
    assert sorted(reference_cdis(store)) == sorted(
        v for s, _, v in store.cdi_history() if s in changed
    )
