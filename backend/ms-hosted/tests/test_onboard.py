"""Onboarding command: clone, history, secret, webhook (D-103, D-167, D-202, D-204, D-263)."""

from pathlib import Path

import pytest
from sqlmodel import Session, select

from ms_hosted.db import Repository, make_engine
from ms_hosted.onboard import OnboardError, onboard
from ms_hosted.secrets import SecretBox
from ms_hosted.settings import Settings
from ms_hosted.storage import repository_store
from tests.gitrepo import source_repo


class FakeClerk:
    def github_token(self, user_id: str) -> str:
        assert user_id == "user_1"
        return "gho_test"


class FakeGitHub:
    def __init__(self, fail: bool = False) -> None:
        self.fail, self.hooks = fail, []

    def get_repo(self, full_name: str) -> dict:
        return {"default_branch": "master", "full_name": full_name}

    def register_webhook(self, full_name: str, url: str, secret: str) -> int:
        if self.fail:
            from ms_hosted.clients import GitHubError

            raise GitHubError(404, "no admin access")
        self.hooks.append((full_name, url, secret))
        return 77


def _setup(tmp_path: Path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'h.db'}",
        data_dir=tmp_path / "data",
        public_url="https://demo.example",
    )
    return settings, make_engine(settings.database_url), SecretBox(SecretBox.new_key())


def test_onboard_clones_records_history_and_registers_webhook(tmp_path: Path) -> None:
    source, _ = source_repo(tmp_path)
    settings, engine, box = _setup(tmp_path)
    gh = FakeGitHub()
    result = onboard(
        "demo/httpx",
        "user_1",
        "org_1",
        settings=settings,
        engine=engine,
        box=box,
        clerk=FakeClerk(),
        github=lambda token: gh,
        clone_url=str(source),
    )
    with Session(engine) as s:
        repo = s.exec(select(Repository)).one()
    assert (repo.full_name, repo.default_branch, repo.tenant_id, repo.github_hook_id) == (
        "demo/httpx",
        "master",
        "org_1",
        77,
    )
    url, secret = gh.hooks[0][1], gh.hooks[0][2]
    assert url == f"https://demo.example/webhooks/github/{repo.id}"
    assert box.open(repo.webhook_secret) == secret and secret not in repo.webhook_secret
    assert result.manual_secret is None and result.merges == 3
    results, _ = repository_store(settings, repo.id)
    assert len(results.history()) == 3  # D-263: history recorded at onboarding


def test_webhook_registration_failure_prints_manual_steps(tmp_path: Path) -> None:
    source, _ = source_repo(tmp_path)
    settings, engine, box = _setup(tmp_path)
    result = onboard(
        "demo/httpx",
        "user_1",
        "org_1",
        settings=settings,
        engine=engine,
        box=box,
        clerk=FakeClerk(),
        github=lambda t: FakeGitHub(fail=True),
        clone_url=str(source),
    )
    assert result.manual_secret and result.webhook_url.startswith(
        "https://demo.example/webhooks/github/"
    )


def test_clone_failure_leaves_nothing(tmp_path: Path) -> None:
    settings, engine, box = _setup(tmp_path)
    with pytest.raises(OnboardError, match="clone failed"):
        onboard(
            "demo/httpx",
            "user_1",
            "org_1",
            settings=settings,
            engine=engine,
            box=box,
            clerk=FakeClerk(),
            github=lambda t: FakeGitHub(),
            clone_url=str(tmp_path / "missing"),
        )
    with Session(engine) as s:
        assert s.exec(select(Repository)).all() == []
    assert not any((settings.data_dir).glob("*/clone.git"))


def test_clone_path_is_stored_absolute(tmp_path: Path, monkeypatch) -> None:
    """Review M4: a relative MS_DATA_DIR must not break a worker started elsewhere."""
    source, _ = source_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    settings, engine, box = _setup(tmp_path)
    settings = Settings(
        database_url=settings.database_url,
        data_dir=Path("rel-data"),
        public_url="https://demo.example",
    )
    onboard(
        "demo/httpx",
        "user_1",
        "org_1",
        settings=settings,
        engine=engine,
        box=box,
        clerk=FakeClerk(),
        github=lambda t: FakeGitHub(),
        clone_url=str(source),
    )
    with Session(engine) as s:
        assert Path(s.exec(select(Repository)).one().clone_path).is_absolute()
