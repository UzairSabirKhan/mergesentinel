"""AnalyzeChange (CD-4b), architecture subset: one (base, head) analysis (D-117, D-169).

Configuration and policies are read from the default branch at the merge base (FR12.15).
A change that edits them gets the edited files validated at head and reported, never applied
(FR12.16). Configuration errors are reported and every analysis that does not need the
invalid part still runs (FR12.13). Plan 02 extends the result; the class name stays.
"""

from dataclasses import dataclass, field

from ms_core.domain.architecture.analyzer import ArchitectureAnalyzer
from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.architecture.impact import ChangeImpact
from ms_core.domain.config import Config, load_config
from ms_core.domain.policy.errors import PolicyIssue
from ms_core.domain.policy.evaluator import PolicyEvaluator, Violation
from ms_core.domain.policy.layers import assign_layers
from ms_core.domain.policy.parser import parse_apl
from ms_core.domain.policy.policy_set import PolicySet, build_policy_set
from ms_core.ports.git import ChangedFile, GitCommandError, GitRepositoryPort

CONFIG_FILE = "ms-config.yaml"


@dataclass(frozen=True)
class AnalysisContext:
    git: GitRepositoryPort
    analyzer: ArchitectureAnalyzer = field(default_factory=ArchitectureAnalyzer)
    evaluator: PolicyEvaluator = field(default_factory=PolicyEvaluator)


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
    def execute(
        self, default_branch: str, head: str, context: AnalysisContext
    ) -> ArchitectureResult:
        git = context.git
        head_sha = git.resolve(head)
        base = git.merge_base(default_branch, head_sha)
        if base == head_sha:
            return ArchitectureResult(base, head_sha, [], ChangeImpact(0.0, 0, 0, 0), [], False, [])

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
        impact = context.analyzer.change_impact(base_graph, head_graph, changed)
        return ArchitectureResult(
            base=base,
            head=head_sha,
            new_violations=violations,
            change_impact=impact,
            config_issues=issues + overlap_warnings,
            policy_files_changed=policy_changed,
            changed_files=changed,
            changed_policy_issues=changed_policy_issues,
            skipped_files=sorted(head_graph.skipped),
        )
