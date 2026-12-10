"""Locating the repository the CLI runs in (read-only git only)."""

import subprocess
from pathlib import Path


def find_repo_root(start: Path) -> Path | None:
    """Top of the working tree containing ``start``, or ``None`` outside a repository."""
    proc = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return Path(proc.stdout.decode("utf-8").strip())


def read_text(path: Path) -> str | None:
    """UTF-8 text of a file, or ``None`` if it cannot be read."""
    try:
        return path.read_bytes().decode("utf-8")
    except OSError, UnicodeDecodeError:
        return None


def git_common_dir(start: Path) -> Path | None:
    """The repository's common git directory, shared by all worktrees (D-197)."""
    proc = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--git-common-dir"],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    raw = Path(proc.stdout.decode("utf-8").strip())
    return (raw if raw.is_absolute() else Path(start) / raw).resolve()
