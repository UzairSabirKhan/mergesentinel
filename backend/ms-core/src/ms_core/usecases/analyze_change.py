"""AnalyzeChange (CD-4b), architecture subset: one (base, head) analysis (D-117, D-169).

Configuration and policies are read from the default branch at the merge base (FR12.15).
A change that edits them gets the edited files validated at head and reported, never applied
(FR12.16). Configuration errors are reported and every analysis that does not need the
invalid part still runs (FR12.13). Plan 02 extends the result; the class name stays.
"""

import json
import tempfile
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from ms_core.domain.architecture.analyzer import ArchitectureAnalyzer
from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.architecture.impact import ChangeImpact
from ms_core.domain.config import Config, load_config
from ms_core.domain.debt.cdi import CdiCalculator, CdiRecord
from ms_core.domain.policy.custom import (
    CustomRule,
    RuleOutcome,
    RuleResult,
    graph_document,
    new_violations,
)
from ms_core.domain.policy.errors import PolicyIssue
from ms_core.domain.policy.evaluator import PolicyEvaluator, Violation
from ms_core.domain.policy.layers import assign_layers
from ms_core.domain.policy.parser import parse_apl
from ms_core.domain.policy.policy_set import PolicySet, build_policy_set
from ms_core.domain.quality import classify
from ms_core.domain.risk.model import RiskModel
from ms_core.domain.risk.scorer import RiskAssessment, RiskScorer
from ms_core.ports.git import ChangedFile, GitCommandError, GitRepositoryPort
from ms_core.ports.models import ModelStorePort
from ms_core.ports.results import ReportRecord, ReportViolation, ResultStorePort
from ms_core.ports.rules import CustomRulePort

CONFIG_FILE = "ms-config.yaml"


@dataclass(frozen=True)
class AnalysisContext:
    git: GitRepositoryPort
    analyzer: ArchitectureAnalyzer = field(default_factory=ArchitectureAnalyzer)
    evaluator: PolicyEvaluator = field(default_factory=PolicyEvaluator)
    models: ModelStorePort | None = None  # None: architecture only (policy-only callers)
    results: ResultStorePort | None = None
    branch: str = ""
    rule_runner: CustomRulePort | None = None  # None: custom rules are not run


@dataclass(frozen=True)
class ArchitectureResult:
    base: str
    head: str
    new_violations: list[Violation]
    change_impact: ChangeImpact
    config_issues: list[PolicyIssue]
    policy_files_changed: bool
    changed_files: list[ChangedFile]
    changed_policy_issues: list[PolicyIssue] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return self.base != self.head


CDI_UNAVAILABLE = "CDI unavailable: run msentinel retrain"


@dataclass(frozen=True)
class GovernanceReport(ArchitectureResult):
    """The full report of one change (SDD CD-2 GovernanceReport; FR16.1: the CLI prints the same
    results as the hosted comment, except the AI summary). Reviewers are deferred (Plan 03
    non-goal) and the CLI never has a summary (NullSummary, D-200)."""

    risk: RiskAssessment | None = None
    cdi: CdiRecord | None = None
    cdi_unavailable: str | None = None
    quality_category: str | None = None
    reviewers: tuple = ()
    summary_status: str = "unavailable"
    custom_rule_results: tuple[RuleOutcome, ...] = ()


def report_record(report: GovernanceReport, branch: str) -> ReportRecord:
    """The stored form of a report (SDD Table 3.19 / CLI ``reports``)."""
    risk, cdi = report.risk, report.cdi
    issues = report.config_issues + report.changed_policy_issues
    return ReportRecord(
        branch=branch,
        base_sha=report.base,
        head_sha=report.head,
        model_version=risk.model_version if risk else None,
        risk_probability=risk.probability if risk else None,
        risk_band=risk.band if risk else None,
        top_contributions=[list(c) for c in risk.contributions] if risk else [],
        change_impact=asdict(report.change_impact),
        cdi_value=cdi.value if cdi else None,
        cdi_mode=cdi.mode if cdi else None,
        cdi_provisional=cdi.provisional if cdi else None,
        cdi_deltas={"raw": cdi.raw.as_dict(), "standardised": cdi.standardised} if cdi else None,
        quality_category=report.quality_category,
        reviewers=list(report.reviewers),
        summary={"status": report.summary_status, "reason": "no AI summary offline"},
        config_errors=[asdict(i) for i in issues] or None,
        violations=[
            ReportViolation(
                v.rule_id,
                v.severity,
                v.source,
                v.line,
                None if v.rule_id.startswith("builtin:") else v.target,
                v.message,
                v.suggested_fix or None,
            )
            for v in report.new_violations
        ],  # fmt: skip
    )


class _NotUtf8:
    """Marker: the file exists but is not valid UTF-8."""


NOT_UTF8 = _NotUtf8()


def _read(git: GitRepositoryPort, rev: str, path: str, present: set[str]) -> str | _NotUtf8 | None:
    if path not in present:
        return None
    try:
        data = git.read_file(rev, path)
    except GitCommandError:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return NOT_UTF8


def load_policies(git: GitRepositoryPort, rev: str) -> tuple[Config, PolicySet, list[PolicyIssue]]:
    """``ms-config.yaml`` and its policy set at ``rev``, with every issue found on the way."""
    present = set(git.list_files(rev))
    raw = _read(git, rev, CONFIG_FILE, present)
    if isinstance(raw, _NotUtf8):
        message = f"{CONFIG_FILE} is not valid UTF-8; defaults used"
        config, issues = Config(), [PolicyIssue("C001", 1, message, CONFIG_FILE)]
    else:
        config, issues = load_config(raw, CONFIG_FILE)
    parsed = []
    for path in config.policies:
        text = _read(git, rev, path, present)
        if text is None:
            issues.append(PolicyIssue("C003", 1, f"policy file not found: {path}", CONFIG_FILE))
        elif isinstance(text, _NotUtf8):
            issues.append(PolicyIssue("E001", 1, "file is not valid UTF-8", path))
        else:
            parsed.append(parse_apl(text, path))
    policy_set = build_policy_set(parsed, config.default_deny_severity)
    return config, policy_set, issues + list(policy_set.issues)


class AnalyzeChange:
    def execute(self, default_branch: str, head: str, context: AnalysisContext) -> GovernanceReport:
        git = context.git
        head_sha = git.resolve(head)
        base = git.merge_base(default_branch, head_sha)
        if base == head_sha:
            return GovernanceReport(base, head_sha, [], ChangeImpact(0.0, 0, 0, 0), [], False, [])

        config, policy_set, issues = load_policies(git, base)
        changed = git.changed_files(base, head_sha)
        changed_paths = {c.path for c in changed} | {c.old_path for c in changed if c.old_path}
        policy_changed = bool(changed_paths & ({CONFIG_FILE} | set(config.policies)))
        changed_policy_issues: list[PolicyIssue] = []
        if policy_changed:
            _, _, head_issues = load_policies(git, head_sha)
            changed_policy_issues = head_issues

        base_graph = context.analyzer.build_graph(git, base)
        head_graph: DependencyGraph = context.analyzer.update_graph(
            base_graph, git, head_sha, changed
        )
        _, overlap_warnings = assign_layers(head_graph.files, policy_set)
        violations = context.evaluator.new_violations(policy_set, base_graph, head_graph, config)
        outcomes: tuple[RuleOutcome, ...] = ()
        if config.custom_rules:  # validated always; run only with a runner (CLI opt-in)
            outcomes, custom = _custom_rules(
                context.rule_runner, git, base, config, policy_set, base_graph, head_graph
            )
            violations = violations + custom
        impact = context.analyzer.change_impact(base_graph, head_graph, changed)
        report = GovernanceReport(
            base=base,
            head=head_sha,
            new_violations=violations,
            change_impact=impact,
            config_issues=issues + overlap_warnings,
            policy_files_changed=policy_changed,
            changed_files=changed,
            changed_policy_issues=changed_policy_issues,
            skipped_files=sorted(head_graph.skipped),
            custom_rule_results=outcomes,
        )
        if context.models is None:
            return report
        # The raw deltas are risk features, so they are computed once and shared (SDD SQ-4).
        scorer = RiskScorer()
        features, raw = scorer.features(git, base, head_sha, base_graph, head_graph, changed)
        model, kind, retraining_needed = _choose_model(context.models)
        risk = scorer.score(features, model, config.risk_bands, kind, retraining_needed)
        calculator = CdiCalculator()
        stored = context.results.current_cdi_parameters() if context.results else None
        cdi = None
        if stored is not None:
            cdi = calculator.compute(calculator.deltas(raw, violations), stored[1])
        history = reference_cdis(context.results) if context.results else []
        report = replace(
            report,
            risk=risk,
            cdi=cdi,
            cdi_unavailable=None if cdi is not None else CDI_UNAVAILABLE,
            quality_category=classify(risk.band, cdi.value if cdi else None, history, violations),
        )
        if context.results is not None:
            context.results.save_report(report_record(report, context.branch))
        return report


def reference_cdis(results: ResultStorePort) -> list[float]:
    """The recorded CDIs the quality category's CDI band compares against: merges with a
    measured change only (Uzair, final review I1), as for the degradation statistics."""
    changed = {m.sha for m in results.history() if m.deltas.measured_change}
    return [value for sha, _, value in results.cdi_history() if sha in changed]


def _choose_model(models: ModelStorePort) -> tuple[RiskModel, str, bool]:
    """The active repository model; otherwise the bundled baseline, flagging retraining when an
    active model exists but cannot be used (schema mismatch or missing files, D-241)."""
    active = models.load_active()
    if active is not None:
        return active, "repository-specific", False
    return models.load_baseline(), "baseline", models.active_version() is not None


def _custom_rules(
    runner: CustomRulePort | None,
    git: GitRepositoryPort,
    base: str,
    config: Config,
    policy_set: PolicySet,
    base_graph: DependencyGraph,
    head_graph: DependencyGraph,
) -> tuple[tuple[RuleOutcome, ...], list[Violation]]:
    """Each configured rule, read at the merge base (FR12.15), checked with ast (CON-18) and run
    through the port; a rule that is missing, invalid, times out or fails is reported and skipped
    (FR12.13). With no runner (the CLI without --run-custom-rules) a valid rule is "not_run"."""
    present = set(git.list_files(base))
    documents = {
        "base.json": graph_document(base_graph, assign_layers(base_graph.files, policy_set)[0]),
        "head.json": graph_document(head_graph, assign_layers(head_graph.files, policy_set)[0]),
    }
    outcomes: list[RuleOutcome] = []
    found: list[Violation] = []
    for path in config.custom_rules:
        source = _read(git, base, path, present)
        if source is None:
            outcomes.append(RuleOutcome(path, None, RuleResult.failed(
                "file not found at the merge base")))  # fmt: skip
            continue
        if isinstance(source, _NotUtf8):
            outcomes.append(RuleOutcome(path, None, RuleResult.failed("file is not valid UTF-8")))
            continue
        rule = CustomRule(path, source, config.custom_rule_timeout_seconds)
        problem = rule.validate()
        if problem is not None:
            outcomes.append(RuleOutcome(path, None, RuleResult.failed(problem)))
            continue
        if runner is None:
            outcomes.append(RuleOutcome(path, rule.rule_id, RuleResult("not_run", (), (), None)))
            continue
        with tempfile.TemporaryDirectory(prefix="ms-rule-") as tmp:
            folder = Path(tmp)
            (folder / "rule.py").write_text(source, encoding="utf-8")
            for name, document in documents.items():
                (folder / name).write_text(json.dumps(document), encoding="utf-8")
            result = runner.run(rule, folder, rule.timeout_s)
        rule_id = rule.rule_id or ""
        outcomes.append(RuleOutcome(path, rule_id, result))
        found += new_violations(rule_id, rule.severity(config.default_deny_severity), result)
    return tuple(outcomes), found
