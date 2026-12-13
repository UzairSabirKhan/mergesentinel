"""Webhook receiver (FR12.1–FR12.5; Table 2.13 E1–E3; D-030, D-166, D-269)."""

from sqlmodel import Session, select

from ms_hosted.db import AnalysisRun, PrEvent, PullRequest
from tests.conftest import pr_payload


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
