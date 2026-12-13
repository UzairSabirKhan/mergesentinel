"""A small source repository with history, policies and a PR branch, for hosted tests."""

import os
import subprocess
from pathlib import Path

CONFIG = "policies:\n  - policies/architecture.apl\nrules:\n  default_deny_severity: high\n"
POLICY = 'layer api = "src/api/**"\nlayer data = "src/data/**"\ndeny api -> data severity high\n'


def git(path: Path, *args: str, when: str = "2024-01-01T00:00:00+00:00") -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
        "GIT_AUTHOR_NAME": "Dev",
        "GIT_AUTHOR_EMAIL": "dev@example.invalid",
        "GIT_COMMITTER_NAME": "Dev",
        "GIT_COMMITTER_EMAIL": "dev@example.invalid",
    }
    return subprocess.run(
        ["git", "-C", str(path), *args], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(path: Path, files: dict[str, str], message: str, when: str) -> str:
    for name, text in files.items():
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", message, when=when)
    return git(path, "rev-parse", "HEAD")


def source_repo(tmp_path: Path) -> tuple[Path, str]:
    """master with three commits; branch 'feature' adds a denied import. Returns (path, head)."""
    repo = tmp_path / "source"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "master")
    commit(
        repo,
        {
            "ms-config.yaml": CONFIG,
            "policies/architecture.apl": POLICY,
            "src/data/y.py": "def load():\n    return 1\n",
            "src/api/x.py": "def handler():\n    return 0\n",
        },
        "init",
        "2024-01-01T00:00:00+00:00",
    )
    commit(
        repo,
        {"src/data/y.py": "def load(a):\n    if a:\n        return 1\n    return 2\n"},
        "Grow load",
        "2024-01-02T00:00:00+00:00",
    )
    commit(repo, {"README.md": "docs\n"}, "Docs", "2024-01-03T00:00:00+00:00")
    git(repo, "checkout", "-q", "-b", "feature")
    head = commit(
        repo,
        {"src/api/x.py": "from src.data import y\n\ndef handler():\n    return y.load(1)\n"},
        "Call data from api",
        "2024-01-04T00:00:00+00:00",
    )
    git(repo, "checkout", "-q", "master")
    # GitHub keeps PR heads under refs/pull/<n>/head (D-117)
    git(repo, "update-ref", "refs/pull/3/head", head)
    return repo, head
