"""``msentinel analyze``, architecture part (Spec 01 §11; FR16.1, FR16.5, FR16.8, FR16.10)."""

import argparse
import sys
from pathlib import Path

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.ports.git import DefaultBranchUnknown, GitCommandError
from ms_core.usecases.analyze_change import AnalysisContext, AnalyzeChange, ArchitectureResult

from ms_cli.repo import find_repo_root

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
        result = AnalyzeChange().execute(default_branch, "HEAD", AnalysisContext(git))
    except GitCommandError as exc:
        return _error(str(exc))
    if not result.has_changes:
        print("no changes to analyse")
        return EXIT_OK
    print(render(result, default_branch))
    return EXIT_FINDINGS if result.new_violations else EXIT_OK


def render(result: ArchitectureResult, default_branch: str) -> str:
    """Plain-text report; every list is sorted so two runs print the same bytes (REL-5)."""
    impact = result.change_impact
    lines = [
        "MergeSentinel analysis",
        f"Base: {result.base[:12]} (merge base with {default_branch})",
        f"Head: {result.head[:12]}",
        f"Changed files: {len(result.changed_files)}",
        "",
        f"Change Impact Score: {impact.score:.3f} "
        f"(direct {impact.direct}, indirect {impact.indirect}, modules {impact.modules})",
        "",
        f"New violations: {len(result.new_violations)}",
    ]
    for v in result.new_violations:
        where = f" (line {v.line})" if v.line is not None else ""
        lines.append(f"  [{v.severity}] {v.rule_id} {v.source} -> {v.target}{where}")
        lines.append(f"      {v.message}")
        lines.append(f"      fix: {v.suggested_fix}")
    if result.config_issues:
        lines += ["", "Configuration issues:"]
        lines += [f"  {i.render()}" for i in result.config_issues]
    if result.policy_files_changed:
        lines += ["", "Policy files changed in this PR; current policies were applied"]
        lines += [f"  {i.render()}" for i in result.changed_policy_issues]
    if result.skipped_files:
        lines += ["", "Skipped (not UTF-8):"]
        lines += [f"  {path}" for path in result.skipped_files]
    return "\n".join(lines)
