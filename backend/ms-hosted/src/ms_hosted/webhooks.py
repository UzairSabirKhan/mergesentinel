"""GitHub webhook receiver (FR12.1–FR12.5; Table 2.13 E1–E3; D-030, D-166, D-269).

Each repository has its own URL and secret. A delivery is verified with HMAC-SHA256 before anything
is read from it; an accepted pull-request event is recorded, deduplicated, and answered with 202
before analysis (FR12.3). The worker does the analysis.
"""

import hashlib
import hmac
import json

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ms_hosted.db import AnalysisRun, PrEvent, PullRequest, Repository, _now

ANALYSED_ACTIONS = ("opened", "reopened", "synchronize")
router = APIRouter()


def valid_signature(secret: str, body: bytes, header: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(header) and hmac.compare_digest(expected, header)


@router.post("/webhooks/github/{repository_id}")
async def github_webhook(repository_id: str, request: Request):  # noqa: ANN201
    state = request.app.state
    body = await request.body()
    with Session(state.engine) as session:
        repo = session.get(Repository, repository_id)
        if repo is None or repo.status != "active":
            raise HTTPException(404, "unknown repository")
        secret = state.box.open(repo.webhook_secret)
        if not valid_signature(secret, body, request.headers.get("X-Hub-Signature-256", "")):
            raise HTTPException(401, "invalid signature")  # FR12.5: nothing recorded
        event = request.headers.get("X-GitHub-Event", "")
        if event == "ping":
            return {"status": "ok"}
        if event != "pull_request":
            return _accepted("ignored")
        payload = json.loads(body)
        pr = payload["pull_request"]
        action = payload.get("action", "")
        if action == "closed":
            _close(session, repo.id, pr["number"])
            return _accepted("closed")
        if action not in ANALYSED_ACTIONS:
            return _accepted("ignored")
        if pr["base"]["ref"] != repo.default_branch:  # FR12.1 business rule, D-166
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
            return _accepted("duplicate")
        record = _upsert_pr(session, repo.id, pr)
        run = AnalysisRun(pull_request_id=record.id, head_sha=record.head_sha)
        session.add(run)
        session.commit()
        return _accepted("pending", run.id)


def _accepted(status: str, run_id: str | None = None):  # noqa: ANN202
    from fastapi.responses import JSONResponse

    return JSONResponse({"status": status, "run_id": run_id}, status_code=202)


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


def _close(session: Session, repository_id: str, number: int) -> None:
    record = session.exec(
        select(PullRequest).where(
            PullRequest.repository_id == repository_id, PullRequest.number == number
        )
    ).first()
    if record is not None:
        record.state = "closed"
        session.add(record)
        session.commit()
