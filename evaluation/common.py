"""Helpers shared by the pilot, the baseline build and the evaluation (not part of ms-core)."""

import subprocess
from pathlib import Path

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.architecture.imports import language_for
from ms_core.domain.history.units import IntegrationUnit, is_bot
from ms_core.domain.risk.labelling import EMPTY_TREE

DATA = Path(__file__).resolve().parents[1].parent / "data"


def clone_for_training(url: str, dest: Path, branch: str) -> Path:
    """D-103 clone: bare, single branch, no tags, blobs over 10 MB left out."""
    if not dest.exists():
        subprocess.run(
            ["git", "clone", "-q", "--bare", "--single-branch", "--branch", branch,
             "--no-tags", "--filter=blob:limit=10m", url, str(dest)],
            check=True,
        )  # fmt: skip
    return dest


def is_row(git: GitCliAdapter, unit: IntegrationUnit) -> bool:
    """A training row: not a bot, and touches at least one supported file (design §5.4)."""
    if is_bot(unit.author_name, unit.author_email):
        return False
    changed = git.changed_files(unit.base or EMPTY_TREE, unit.sha)
    return any(language_for(c.path) or (c.old_path and language_for(c.old_path)) for c in changed)
