"""``msentinel analyze`` (Spec 01 §11, Plan 03; FR16.1–FR16.5, FR16.8, FR16.10).

The report follows SRS Figure 2.8.1.2: base and model, risk with its three largest
contributions, Change Impact Score, new violations, CDI delta (Limited Debt Mode), PR Quality
Category and the exit status. Reviewer suggestions are deferred, so no reviewers line is printed.
"""

import argparse
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.risk.scorer import RiskAssessment
from ms_core.ports.git import DefaultBranchUnknown, GitCommandError
from ms_core.usecases.analyze_change import AnalysisContext, AnalyzeChange, GovernanceReport

from ms_cli.repo import find_repo_root, git_common_dir
from ms_cli.rule_runner import LocalRuleRunner
from ms_cli.storage import SqliteResultStore, UnsupportedSchema, open_storage

EXIT_OK, EXIT_FINDINGS, EXIT_ERROR = 0, 1, 2


def _error(message: str) -> int:
    print(f"msentinel: {message}", file=sys.stderr)
    return EXIT_ERROR


def run_analyze(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd())
    if root is None:
        return _error("not inside a git repository")
    git = GitCliAdapter(root)
    if git.is_shallow():
        return _error(
            "this is a shallow clone; analysis needs the full history (run 'git fetch --unshallow')"
        )
    try:
        default_branch = args.base or git.default_branch()
    except DefaultBranchUnknown as exc:
        return _error(str(exc))
    if git.has_uncommitted_changes():
        print(
            "msentinel: warning: uncommitted changes are not analysed; only committed changes are",
            file=sys.stderr,
        )
    try:
        results, models = open_storage(git_common_dir(root), args.model_dir)
    except UnsupportedSchema as exc:
        return _error(str(exc))
    branch = _current_branch(root)
    context = AnalysisContext(
        git,
        models=models,
        results=results,
        branch=branch,
        rule_runner=LocalRuleRunner() if args.run_custom_rules else None,  # opt-in
    )
    try:
        report = AnalyzeChange().execute(default_branch, "HEAD", context)
    except GitCommandError as exc:
        return _error(str(exc))
    if not report.has_changes:
        print("no changes to analyse")
        return EXIT_OK
    code = EXIT_FINDINGS if report.new_violations else EXIT_OK
    print(render(report, default_branch, results, code))
    return code


def _current_branch(root: Path) -> str:
    proc = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True, check=False,
    )  # fmt: skip
    return proc.stdout.decode("utf-8", "replace").strip() or "HEAD"


def _age_days(when: str | None) -> int | None:
    if not when:
        return None
    then = datetime.fromisoformat(when)
    return max(0, (datetime.now(UTC) - then).days)


def model_line(risk: RiskAssessment, results: SqliteResultStore) -> str:
    when = risk.trained_at
    if risk.model_kind == "repository-specific":
        when = results.trained_at(risk.model_version) or when
    age = _age_days(when)
    text = f"Model: {risk.model_kind}" + (f", {days(age)} old" if age is not None else "")
    if risk.retraining_needed:
        text += (
            " (retraining needed: the stored repository model cannot be used; "
            "run msentinel retrain)"
        )
    return text


def days(n: int) -> str:
    return f"{n} day" if n == 1 else f"{n} days"


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.3g}"


def render(
    report: GovernanceReport, default_branch: str, results: SqliteResultStore, code: int
) -> str:
    """Plain-text report; every list is sorted so two runs print the same bytes (REL-5)."""
    risk = report.risk
    lines = [f"Base: {default_branch} (merge base {report.base[:7]})  " + model_line(risk, results)]
    lines.append(f"Risk: {risk.probability:.2f} ({risk.band.capitalize()})")
    width = max((len(f"{n} = {_number(v)}") for n, v, _ in risk.contributions), default=0)
    for name, value, contribution in risk.contributions:
        label = f"{name} = {_number(value)}"
        lines.append(f"  {label.ljust(width)}  {contribution:+.2f}")
    lines.append(f"Change Impact Score: {report.change_impact.score:.2f}")
    lines.append(f"New violations: {len(report.new_violations)}")
    for v in report.new_violations:
        where = f"{v.source}:{v.line}" if v.line is not None else v.source
        lines.append(f"  {v.severity.upper():<9} {where}  {v.rule_id}")
        if not v.rule_id.startswith(("builtin:", "custom:")):
            lines.append(f"      {v.source} -> {v.target}")
        lines.append(f"      {v.message}")
        if v.suggested_fix:
            lines.append(f"      fix: {v.suggested_fix}")
    if report.cdi is not None:
        lines.append(f"CDI delta: {report.cdi.value:+.2f} (Limited Debt Mode, provisional)")
    else:
        lines.append(report.cdi_unavailable or "CDI unavailable")
    lines.append(f"PR Quality Category: {report.quality_category.capitalize()}")
    if report.custom_rule_results:
        lines.append("Custom rules:")
        for o in report.custom_rule_results:
            status = o.result.status.replace("_", " ")
            if o.result.status == "not_run":
                status = "not run (pass --run-custom-rules to run it)"
            detail = f" ({o.result.error})" if o.result.error else ""
            name = f"{o.rule_id} ({o.path})" if o.rule_id else o.path
            lines.append(f"  {name}: {status}{detail}")
    if report.config_issues:
        lines += ["Configuration issues:"]
        lines += [f"  {i.render()}" for i in report.config_issues]
    if report.policy_files_changed:
        lines += ["Policy files changed in this PR; current policies were applied"]
        lines += [f"  {i.render()}" for i in report.changed_policy_issues]
    if report.skipped_files:
        lines += ["Skipped (not UTF-8):"]
        lines += [f"  {path}" for path in report.skipped_files]
    reason = "new violations found" if code == EXIT_FINDINGS else "no new violations"
    if any(o.result.status == "not_run" for o in report.custom_rule_results):
        reason += "; custom rules not run"  # a skipped rule must not read as a clean pass
    lines.append(f"Exit status: {code} ({reason})")
    return "\n".join(lines)
