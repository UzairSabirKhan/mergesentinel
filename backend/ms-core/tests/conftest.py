"""Shared fixtures: reproducible throw-away git repositories."""

import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

DEFAULT_WHEN = "2024-01-01T00:00:00+00:00"


def run_git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env={**os.environ, **(env or {})},
    )
    return result.stdout.decode("utf-8").strip()


@dataclass
class GitRepo:
    path: Path

    def git(self, *args: str, env: dict[str, str] | None = None) -> str:
        return run_git(self.path, *args, env=env)

    def commit(
        self,
        files: dict[str, str | None],
        msg: str = "change",
        author: str = "a <a@x>",
        when: str = DEFAULT_WHEN,
        committed: str | None = None,
    ) -> str:
        """Write (or delete, for ``None``) files, commit them, return the new SHA."""
        for rel, content in files.items():
            target = self.path / rel
            if content is None:
                self.git("rm", "-q", "--", rel)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
            self.git("add", "--", rel)
        name, _, email = author.partition(" <")
        env = {
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email.rstrip(">"),
            "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email.rstrip(">"),
            "GIT_COMMITTER_DATE": committed or when,
        }
        self.git("commit", "-q", "--allow-empty", "-m", msg, env=env)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def git_repo(tmp_path: Path) -> GitRepo:
    path = tmp_path / "repo"
    path.mkdir()
    run_git(path, "init", "-q", "-b", "main")
    run_git(path, "config", "user.name", "fixture")
    run_git(path, "config", "user.email", "fixture@example.invalid")
    run_git(path, "config", "commit.gpgsign", "false")
    return GitRepo(path)


@pytest.fixture
def make_repo(tmp_path: Path) -> Callable[[str], GitRepo]:
    """Factory for extra repositories in one test (clones, remotes)."""

    def _make(name: str) -> GitRepo:
        path = tmp_path / name
        path.mkdir()
        run_git(path, "init", "-q", "-b", "main")
        return GitRepo(path)

    return _make


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):  # noqa: ANN001, ANN201, ARG001
    """Show each automated test case ID (ATC-xx, the report's RTM) beside the test's name."""
    outcome = yield
    marker = item.get_closest_marker("atc")
    if marker is not None:
        report = outcome.get_result()
        report.nodeid = f"{report.nodeid} [{marker.args[0]}]"
        if ("atc", marker.args[0]) not in report.user_properties:
            report.user_properties.append(("atc", marker.args[0]))
