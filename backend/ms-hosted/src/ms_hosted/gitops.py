"""Hosted git operations with the admin's token (D-103, D-117, D-204).

The token reaches git through GIT_CONFIG_* environment variables, so it is neither on the command
line (visible in the process list) nor written to the clone's config.
"""

import base64
import os
import subprocess
from pathlib import Path

_SAFE = {"GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}


class GitOpError(Exception):
    pass


def _env(token: str | None) -> dict[str, str]:
    env = {**os.environ, **_SAFE}
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update(
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="http.extraHeader",
            GIT_CONFIG_VALUE_0=f"Authorization: Basic {basic}",
        )
    return env


def _run(args: list[str], token: str | None) -> str:
    proc = subprocess.run(args, env=_env(token), capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        message = proc.stderr.strip().splitlines()[-1:] or ["git failed"]
        raise GitOpError(message[0].replace(token or "\0", "***"))
    return proc.stdout.strip()


def clone(url: str, dest: Path, branch: str, token: str | None) -> None:
    """D-103: bare, single branch, no tags, blobs over 10 MB left out."""
    _run(
        [
            "git",
            "clone",
            "-q",
            "--bare",
            "--single-branch",
            "--branch",
            branch,
            "--no-tags",
            "--filter=blob:limit=10m",
            url,
            str(dest),
        ],
        token,
    )


def fetch_pull_head(clone_path: Path, number: int, token: str | None) -> str:
    """Fetch refs/pull/<n>/head into the clone (D-117) and return the commit it names."""
    ref = f"refs/ms/pull/{number}"
    _run(
        [
            "git",
            "-C",
            str(clone_path),
            "fetch",
            "-q",
            "--no-tags",
            "--force",
            "origin",
            f"+refs/pull/{number}/head:{ref}",
        ],
        token,
    )
    return _run(["git", "-C", str(clone_path), "rev-parse", "--verify", ref], None)


def fetch_branch(clone_path: Path, branch: str, token: str | None) -> None:
    _run(
        [
            "git",
            "-C",
            str(clone_path),
            "fetch",
            "-q",
            "--no-tags",
            "--force",
            "origin",
            f"+refs/heads/{branch}:refs/heads/{branch}",
        ],
        token,
    )
