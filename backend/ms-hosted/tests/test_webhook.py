"""Webhook receiver (FR12.1–FR12.5; Table 2.13 E1–E3; D-030, D-166, D-269)."""

import hashlib
import hmac

from sqlmodel import Session, select

from ms_hosted.db import AnalysisRun, PrEvent, PullRequest, Repository
from tests.conftest import SECRET, pr_payload


def _count(hosted, table) -> int:
    with Session(hosted.engine) as s:
        return len(s.exec(select(table)).all())


def test_bad_or_missing_signature_rejected_and_nothing_stored(hosted) -> None:
    assert hosted.deliver(pr_payload(), secret="wrong").status_code == 401
    assert hosted.deliver(pr_payload(), signature="").status_code == 401
    assert (_count(hosted, PrEvent), _count(hosted, PullRequest), _count(hosted, AnalysisRun)) == (
        0,
        0,
        0,
    )


def test_unknown_repository_404(hosted) -> None:
    assert hosted.deliver(pr_payload(), repo_id="nope").status_code == 404


def test_ping_ok(hosted) -> None:
    assert hosted.deliver({"zen": "hi"}, event="ping").status_code == 200


def test_opened_pr_is_acknowledged_pending(hosted) -> None:
    response = hosted.deliver(pr_payload())
    assert response.status_code == 202 and response.json()["status"] == "pending"
    with Session(hosted.engine) as s:
        pr = s.exec(select(PullRequest)).one()
        run = s.exec(select(AnalysisRun)).one()
    assert (pr.number, pr.title, pr.author, pr.head_sha) == (
        3,
        "Reuse the client's default sentinel",
        "uzair",
        "a" * 40,
    )
    assert (run.pull_request_id, run.head_sha, run.status) == (pr.id, "a" * 40, "pending")


def test_duplicate_delivery_ignored(hosted) -> None:
    hosted.deliver(pr_payload())
    again = hosted.deliver(pr_payload())
    assert again.status_code == 202 and again.json()["status"] == "duplicate"
    assert _count(hosted, AnalysisRun) == 1


def test_new_head_creates_a_new_run(hosted) -> None:
    hosted.deliver(pr_payload())
    hosted.deliver(pr_payload("synchronize", head="b" * 40))
    with Session(hosted.engine) as s:
        assert sorted(r.head_sha[0] for r in s.exec(select(AnalysisRun)).all()) == ["a", "b"]
        assert s.exec(select(PullRequest)).one().head_sha == "b" * 40


def test_other_base_branch_ignored(hosted) -> None:
    response = hosted.deliver(pr_payload(base="develop"))
    assert response.status_code == 202 and response.json()["status"] == "ignored"
    assert _count(hosted, AnalysisRun) == 0


def test_closed_marks_pr_closed_without_a_run(hosted) -> None:
    hosted.deliver(pr_payload())
    hosted.deliver(pr_payload("closed"))
    with Session(hosted.engine) as s:
        assert s.exec(select(PullRequest)).one().state == "closed"
        assert len(s.exec(select(AnalysisRun)).all()) == 1


def test_push_back_to_an_earlier_head_is_analysed_again(hosted) -> None:
    """Review I2: opened A, sync B, sync A, sync B - the last is a real push, not a redelivery."""
    a, b = "a" * 40, "b" * 40
    for action, head in [("opened", a), ("synchronize", b), ("synchronize", a)]:
        assert hosted.deliver(pr_payload(action, head=head)).status_code == 202
    response = hosted.deliver(pr_payload("synchronize", head=b))
    assert response.json()["status"] == "pending"
    with Session(hosted.engine) as s:
        assert s.exec(select(PullRequest)).one().head_sha == b
        assert len(s.exec(select(AnalysisRun)).all()) == 4


def test_redelivery_of_the_current_head_stays_a_duplicate(hosted) -> None:
    hosted.deliver(pr_payload("opened"))
    assert hosted.deliver(pr_payload("opened")).json()["status"] == "duplicate"
    assert _count(hosted, AnalysisRun) == 1


def test_malformed_payload_with_valid_signature_is_400(hosted) -> None:
    body = b"{not json"
    sig = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    headers = {"X-GitHub-Event": "pull_request", "X-Hub-Signature-256": sig}
    url = f"/webhooks/github/{hosted.repo_id}"
    assert hosted.client.post(url, content=body, headers=headers).status_code == 400
    assert hosted.deliver({"action": "opened"}).status_code == 400  # no pull_request
    assert _count(hosted, PrEvent) == 0


def test_non_ascii_signature_header_is_401_not_500(hosted) -> None:
    url = f"/webhooks/github/{hosted.repo_id}"
    headers = [(b"X-GitHub-Event", b"pull_request"), (b"X-Hub-Signature-256", b"sha256=\xff\xfe")]
    assert hosted.client.post(url, content=b"{}", headers=headers).status_code == 401


def test_secret_sealed_with_another_key_is_reported(hosted, caplog) -> None:
    from ms_hosted.secrets import SecretBox

    with Session(hosted.engine) as s:
        repo = s.get(Repository, hosted.repo_id)
        repo.webhook_secret = SecretBox(SecretBox.new_key()).seal(SECRET)
        s.add(repo)
        s.commit()
    response = hosted.deliver(pr_payload())
    assert response.status_code == 500 and "MS_FERNET_KEY" in response.json()["detail"]
    assert "MS_FERNET_KEY" in caplog.text
