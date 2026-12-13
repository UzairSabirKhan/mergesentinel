"""GitHub webhook receiver (FR12.1–FR12.5; Table 2.13 E1–E3; D-030, D-166, D-269).

Each repository has its own URL and secret. A delivery is verified with HMAC-SHA256 before anything
is read from it; an accepted pull-request event is recorded, deduplicated, and answered with 202
before analysis (FR12.3). The worker does the analysis.
"""

import hashlib
import hmac
import json
import logging

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ms_hosted.db import AnalysisRun, MergeJob, PrEvent, PullRequest, Repository, _now

ANALYSED_ACTIONS = ("opened", "reopened", "synchronize")
log = logging.getLogger("ms_hosted.webhooks")
router = APIRouter()


def valid_signature(secret: str, body: bytes, header: bytes) -> bool:
    """Constant-time; compared as bytes so a non-ASCII header is a mismatch, not an error."""
    expected = b"sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest().encode()
    return bool(header) and hmac.compare_digest(expected, header)


def _header(request: Request, name: bytes) -> bytes:
    return next((v for k, v in request.headers.raw if k.lower() == name), b"")


@router.post("/webhooks/github/{repository_id}")
async def github_webhook(repository_id: str, request: Request):  # noqa: ANN201
    state = request.app.state
    body = await request.body()
    with Session(state.engine) as session:
        repo = session.get(Repository, repository_id)
        if repo is None or repo.status != "active":
            raise HTTPException(404, "unknown repository")
        try:
            secret = state.box.open(repo.webhook_secret)
        except InvalidToken:
            message = "webhook secret cannot be decrypted: MS_FERNET_KEY differs from onboarding"
            log.error("%s (repository %s)", message, repository_id)
            raise HTTPException(500, message) from None
        if not valid_signature(secret, body, _header(request, b"x-hub-signature-256")):
            raise HTTPException(401, "invalid signature")  # FR12.5: nothing recorded
        event = request.headers.get("X-GitHub-Event", "")
        if event == "ping":
            return {"status": "ok"}
        if event != "pull_request":
            return _accepted("ignored")
        try:
            payload = json.loads(body)
            pr = payload["pull_request"]
            action = payload.get("action", "")
            number, head, base = pr["number"], pr["head"]["sha"], pr["base"]["ref"]
            _required = (pr["id"], pr["head"]["ref"])  # read below; fail here, not later
        except ValueError, KeyError, TypeError, AttributeError:
            raise HTTPException(400, "malformed pull_request payload") from None
        if action == "closed":
            merged = pr.get("merged") is True
            _close(session, repo.id, number, "merged" if merged else "closed")
            if not merged:
                return _accepted("closed")  # FR13.9: no merge recorded
            _queue_merge_job(session, repo.id)
            return _accepted("merged")
        if action not in ANALYSED_ACTIONS:
            return _accepted("ignored")
        if base != repo.default_branch:  # FR12.1 business rule, D-166
            return _accepted("ignored")
        session.add(
            PrEvent(
                repository_id=repo.id,
                pull_request_id=pr["id"],
                number=pr["number"],
                head_sha=pr["head"]["sha"],
                event_type=event,
                action=action,
            )
        )
        try:
            session.flush()
        except IntegrityError:  # FR12.4: already recorded
            session.rollback()
            if not _moved(session, repo.id, number, head):
                return _accepted("duplicate")
            # Same (PR, head, event, action) as an earlier delivery, but the PR has moved
            # since: a push back to an earlier head, which must be analysed (review I2).
        record = _upsert_pr(session, repo.id, pr)
        run = AnalysisRun(pull_request_id=record.id, head_sha=record.head_sha)
        session.add(run)
        session.commit()
        return _accepted("pending", run.id)


def _accepted(status: str, run_id: str | None = None):  # noqa: ANN202
    from fastapi.responses import JSONResponse

    return JSONResponse({"status": status, "run_id": run_id}, status_code=202)


def _moved(session: Session, repository_id: str, number: int, head: str) -> bool:
    record = session.exec(
        select(PullRequest).where(
            PullRequest.repository_id == repository_id, PullRequest.number == number
        )  # fmt: skip
    ).first()
    return record is not None and record.head_sha != head


def _upsert_pr(session: Session, repository_id: str, pr: dict) -> PullRequest:
    record = session.exec(
        select(PullRequest).where(
            PullRequest.repository_id == repository_id, PullRequest.number == pr["number"]
        )
    ).first()
    if record is None:
        record = PullRequest(
            repository_id=repository_id,
            github_id=pr["id"],
            number=pr["number"],
            title="",
            author="",
            head_ref="",
            base_ref="",
            head_sha="",
        )
    record.title = pr.get("title", "")
    record.author = (pr.get("user") or {}).get("login", "")
    record.head_ref = pr["head"]["ref"]
    record.base_ref = pr["base"]["ref"]
    record.head_sha = pr["head"]["sha"]
    record.additions = int(pr.get("additions") or 0)
    record.deletions = int(pr.get("deletions") or 0)
    record.state = "open"
    record.updated_at = _now()
    session.add(record)
    session.flush()
    return record


def _queue_merge_job(session: Session, repository_id: str) -> None:
    """One pending job per repository: a merge arriving while one waits is recorded by it."""
    waiting = session.exec(
        select(MergeJob).where(
            MergeJob.repository_id == repository_id, MergeJob.status == "pending"
        )
    ).first()
    if waiting is None:
        session.add(MergeJob(repository_id=repository_id))
        session.commit()


def _close(session: Session, repository_id: str, number: int, state: str) -> None:
    record = session.exec(
        select(PullRequest).where(
            PullRequest.repository_id == repository_id, PullRequest.number == number
        )
    ).first()
    if record is not None:
        record.state = state  # the report stays as it was (FR13.10)
        session.add(record)
        session.commit()
