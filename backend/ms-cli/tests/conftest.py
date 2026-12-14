"""Fixtures for CLI tests: a throw-away repository with fixed dates."""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest


@dataclass
class Repo:
    path: Path

    def git(self, *args: str) -> str:
        env = {
            **os.environ,
            "GIT_AUTHOR_DATE": "2024-01-01T00:00:00+00:00",
            "GIT_COMMITTER_DATE": "2024-01-01T00:00:00+00:00",
        }
        out = subprocess.run(
            ["git", "-C", str(self.path), *args], check=True, capture_output=True, env=env
        )
        return out.stdout.decode().strip()

    def write(self, files: dict[str, str]) -> None:
        for rel, content in files.items():
            target = self.path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    def commit(self, files: dict[str, str], msg: str = "change") -> str:
        self.write(files)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", msg)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    path = tmp_path / "repo"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    r = Repo(path)
    r.git("config", "user.name", "a")
    r.git("config", "user.email", "a@x")
    r.git("config", "commit.gpgsign", "false")
    monkeypatch.chdir(path)
    return r


POLICY = (
    'layer api = "src/api/**"\n'
    'layer service = "src/services/**"\n'
    'layer data = "src/data/**"\n'
    "allow api -> service\n"
)
CONFIG = "policies:\n  - policies/architecture.apl\n"


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    """A clone of an upstream repository, so ``origin/HEAD`` is set, on branch ``feature``."""
    upstream = Repo(tmp_path / "upstream")
    upstream.path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(upstream.path)], check=True)
    upstream.git("config", "user.name", "a")
    upstream.git("config", "user.email", "a@x")
    upstream.git("config", "receive.denyCurrentBranch", "updateInstead")
    upstream.commit(
        {
            "ms-config.yaml": CONFIG,
            "policies/architecture.apl": POLICY,
            "src/api/x.py": "from src.services import s\n",
            "src/services/s.py": "",
            "src/data/y.py": "",
            "README.md": "demo\n",
        },
        "initial",
    )
    clone = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(upstream.path), str(clone)], check=True)
    repo = Repo(clone)
    repo.git("config", "user.name", "a")
    repo.git("config", "user.email", "a@x")
    repo.git("checkout", "-q", "-b", "feature")
    monkeypatch.chdir(clone)
    return repo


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
