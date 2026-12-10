"""``msentinel retrain`` (FR14.4–FR14.10, FR16.7, FR16.8; D-087, D-180, D-263, SDD AD-10/SQ-11).

Trains on the default branch's tip with the same TrainModel as the hosted platform, records the
merge history while replaying (D-263), and prints the model type, the labelled positives against
the minimum, the calibration status, the model age and the merges recorded. A run with too few
positives keeps the baseline and succeeds (exit 0); a failed run keeps the current model (exit 2).
"""

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.debt.cdi import MIN_HISTORY
from ms_core.domain.risk.model import MIN_TRAIN_POSITIVES, MIN_VALIDATION_POSITIVES
from ms_core.ports.git import DefaultBranchUnknown, GitCommandError
from ms_core.ports.results import ErosionState, MergeRecord
from ms_core.usecases.train_model import TrainingRun, TrainModel

from ms_cli.analyze_cmd import EXIT_ERROR, EXIT_OK, _age_days, _error, days
from ms_cli.repo import find_repo_root, git_common_dir
from ms_cli.storage import UnsupportedSchema, open_storage


def degradation_line(merges: list[MergeRecord]) -> str:
    """The 30-day state of the latest recorded merge, dated so an old state does not read as
    this month's (spec §5, §9; final review M4). The minimum counts merges with a measured
    change, the population the statistics use (C1)."""
    if merges:
        latest = max(merges, key=lambda m: m.merged_at)
        if latest.degradation_state is not None:
            label = " ".join(w.capitalize() for w in latest.degradation_state.split("_"))
            return f"Degradation (30 days to {latest.merged_at:%Y-%m-%d}): {label}"
    measured = sum(m.deltas.measured_change for m in merges)
    return (
        f"Degradation (30 days): insufficient history ({measured} of {MIN_HISTORY} merges "
        "with measured changes)"
    )


def erosion_lines(states: list[ErosionState], merges: int) -> list[str]:
    """Each eroding layer pair over 30 days (spec §9), or why there is none."""
    if merges < MIN_HISTORY:
        return [f"Erosion (30 days): insufficient history ({merges} of {MIN_HISTORY} merges)"]
    eroding = sorted(
        (s for s in states if s.window == "30d" and s.state == "eroding"),
        key=lambda s: (s.source_layer, s.target_layer),
    )
    if not eroding:
        return ["Erosion (30 days): no eroding layer pairs"]
    return [
        f"Eroding: {s.source_layer} -> {s.target_layer} (+{s.flow} edges, {s.stock} open)"
        for s in eroding
    ]


def run_retrain(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd())
    if root is None:
        return _error("not inside a git repository")
    git = GitCliAdapter(root)
    if git.is_shallow():
        return _error(
            "this is a shallow clone; training needs the full history (run 'git fetch --unshallow')"
        )
    try:
        default_branch = args.base or git.default_branch()
        tip = git.resolve(default_branch)
    except (DefaultBranchUnknown, GitCommandError) as exc:
        return _error(str(exc))
    try:
        results, models = open_storage(git_common_dir(root), args.model_dir)
    except UnsupportedSchema as exc:
        return _error(str(exc))
    run = TrainingRun.start("cli", datetime.now(UTC))
    result = TrainModel(git, models, results=results).execute(run, lambda: False, tip)
    done = result.run
    if done.status != "succeeded":
        print(
            f"msentinel: retrain failed ({done.reason}); the current model is kept", file=sys.stderr
        )
        return EXIT_ERROR
    history = result.history
    commits = history.total_merges if history else 0
    lines = [f"Retrained on {default_branch} ({tip[:7]}): {commits} integration commits"]
    lines.append(f"Model in use: {done.model_type}")
    if done.reason:
        lines.append(f"  {done.reason}")
    lines.append(
        f"Labelled positives: {done.positives} "
        f"(minimum {MIN_TRAIN_POSITIVES} training / {MIN_VALIDATION_POSITIVES} validation)"
    )
    active = models.load_active()
    if active is not None:
        lines.append("Calibration: calibrated")
        age = _age_days(results.trained_at(active.version))
    else:
        baseline = models.load_baseline()
        lines.append("Calibration: calibrated (bundled baseline)")
        dates = [r.get("snapshot_date") for r in baseline.manifest.get("repositories", [])]
        age = _age_days(max((d for d in dates if d), default=None))
    if done.model_version is not None and (active is None or active.version != done.model_version):
        produced = models.load(done.model_version)
        status = produced.calibration.status
        if produced.calibration.reason:
            status += f" ({produced.calibration.reason})"
        lines.append(f"New model {done.model_version}: {status}")
    lines.append(f"Model age: {days(age if age is not None else 0)}")
    if history is not None:
        lines.append(
            f"Merges recorded: {history.merges_recorded} new, {history.total_merges} in history"
        )
        merges = results.history()
        lines.append(degradation_line(merges))
        lines += erosion_lines(results.erosion_states(), len(merges))
    print("\n".join(lines))
    return EXIT_OK
