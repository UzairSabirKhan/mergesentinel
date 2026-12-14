"""Shared fixtures: an app on SQLite with a sealed per-repository webhook secret."""

import hashlib
import hmac
import json
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from ms_hosted.app import create_app
from ms_hosted.db import Repository, make_engine
from ms_hosted.secrets import SecretBox
from ms_hosted.settings import Settings

SECRET = "s3cret"


@dataclass
class Hosted:
    client: TestClient
    engine: object
    box: SecretBox
    repo_id: str

    def deliver(
        self,
        payload: dict,
        event: str = "pull_request",
        secret: str = SECRET,
        repo_id: str | None = None,
        signature: str | None = None,
    ):
        body = json.dumps(payload).encode()
        sig = (
            signature
            if signature is not None
            else "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        )
        headers = {
            "X-GitHub-Event": event,
            "X-Hub-Signature-256": sig,
            "Content-Type": "application/json",
        }
        return self.client.post(
            f"/webhooks/github/{repo_id or self.repo_id}", content=body, headers=headers
        )


@pytest.fixture
def hosted(tmp_path) -> Hosted:
    box = SecretBox(SecretBox.new_key())
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'h.db'}", data_dir=tmp_path)
    engine = make_engine(settings.database_url)
    with Session(engine) as s:
        repo = Repository(
            tenant_id="org_1",
            full_name="demo/httpx",
            default_branch="master",
            clone_path=str(tmp_path / "clone"),
            admin_user_id="user_1",
            webhook_secret=box.seal(SECRET),
        )
        s.add(repo)
        s.commit()
        repo_id = repo.id
    app = create_app(settings, engine=engine, box=box)
    return Hosted(TestClient(app), engine, box, repo_id)


def pr_payload(
    action: str = "opened",
    number: int = 3,
    head: str = "a" * 40,
    base: str = "master",
    pr_id: int = 1001,
) -> dict:
    return {
        "action": action,
        "number": number,
        "pull_request": {
            "id": pr_id,
            "number": number,
            "title": "Reuse the client's default sentinel",
            "user": {"login": "uzair"},
            "head": {"ref": "demo/transport-shortcut", "sha": head},
            "base": {"ref": base},
            "additions": 1,
            "deletions": 0,
            "state": "open",
        },
        "repository": {"full_name": "demo/httpx"},
    }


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
