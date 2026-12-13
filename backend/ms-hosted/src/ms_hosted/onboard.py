"""Onboard a repository (demo slice; FR2.8 and FR14.1–14.3 done as a command, not the M2 dialog).

Fetches the admin's GitHub token from Clerk (D-204), clones per D-103, runs TrainModel once so the
merge history, CDI and quality exist (D-263), creates a per-repository webhook secret sealed with
Fernet (D-202) and registers the webhook (D-167). If registration fails, the URL and secret are
returned for the admin to add by hand. A failure before the row is written leaves nothing behind.
"""

import secrets
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.usecases.train_model import TrainingRun, TrainModel
from sqlmodel import Session

from ms_hosted.clients import GitHubClient, GitHubError
from ms_hosted.db import Repository, _id
from ms_hosted.gitops import GitOpError, clone
from ms_hosted.secrets import SecretBox
from ms_hosted.settings import Settings
from ms_hosted.storage import clone_dir, repository_dir, repository_store


class OnboardError(Exception):
    pass


@dataclass(frozen=True)
class OnboardResult:
    repository_id: str
    webhook_url: str
    manual_secret: str | None  # set only when the webhook could not be registered
    merges: int
    model_type: str


def onboard(
    full_name: str,
    admin_user_id: str,
    tenant_id: str,
    *,
    settings: Settings,
    engine,
    box: SecretBox,
    clerk,
    github: Callable[[str], GitHubClient],
    clone_url: str | None = None,
) -> OnboardResult:  # noqa: ANN001
    token = clerk.github_token(admin_user_id)
    gh = github(token)
    branch = gh.get_repo(full_name)["default_branch"]
    repository_id = _id()
    root = repository_dir(settings, repository_id)
    path = clone_dir(settings, repository_id)
    try:
        root.mkdir(parents=True)
        try:
            clone(clone_url or f"https://github.com/{full_name}.git", path, branch, token)
        except GitOpError as exc:
            raise OnboardError(f"clone failed: {exc}") from exc
        git = GitCliAdapter(path)
        results, models = repository_store(settings, repository_id)
        run = TrainingRun.start("onboarding", datetime.now(UTC))
        trained = TrainModel(git, models, results=results).execute(
            run, lambda: False, git.resolve(branch)
        )
        if trained.run.status != "succeeded":
            raise OnboardError(f"training failed: {trained.run.reason}")
    except BaseException:
        shutil.rmtree(root, ignore_errors=True)
        raise
    secret = secrets.token_hex(32)
    url = f"{settings.public_url}/webhooks/github/{repository_id}"
    try:
        hook_id: int | None = gh.register_webhook(full_name, url, secret)
    except GitHubError:
        hook_id = None
    repo = Repository(
        id=repository_id,
        tenant_id=tenant_id,
        full_name=full_name,
        default_branch=branch,
        clone_path=str(path),
        admin_user_id=admin_user_id,
        webhook_secret=box.seal(secret),
        github_hook_id=hook_id,
        model_type=trained.run.model_type,
    )
    with Session(engine) as session:
        session.add(repo)
        session.commit()
    merges = trained.history.total_merges if trained.history else 0
    return OnboardResult(
        repository_id, url, None if hook_id else secret, merges, trained.run.model_type
    )
