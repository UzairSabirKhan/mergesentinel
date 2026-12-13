"""The analysis worker (demo slice: one process polling the database, no queue; design note).

A run is claimed with a conditional update and a lease (D-206). The PR head is fetched into the
clone and its SHA checked (D-117); a run whose PR has moved on is Superseded without a comment
(D-215, D-227). One governance comment per PR is created, then updated; a deleted comment is
posted again (FR12.1, D-244). A failure sets Failed and posts a short notice (Table 2.14 E9, D-172).
"""

import json
import logging
import time
from datetime import UTC, datetime, timedelta

from ms_cli.rule_runner import LocalRuleRunner
from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.usecases.analyze_change import AnalysisContext, AnalyzeChange
from sqlalchemy import or_, update
from sqlmodel import Session, select

from ms_hosted.comment import render_comment, render_failed, report_body
from ms_hosted.db import AnalysisRun, PullRequest, Report, Repository
from ms_hosted.gitops import fetch_branch, fetch_pull_head
from ms_hosted.history import claim_merge_job, record_merges
from ms_hosted.settings import Settings
from ms_hosted.storage import repository_store

log = logging.getLogger("ms_hosted.worker")
MAX_ATTEMPTS = 3


def claim_next(engine, lease_seconds: int, now: datetime | None = None) -> str | None:  # noqa: ANN001
    """Claim the oldest Pending run, or an Analyzing run whose lease ran out (a worker died).
    A run whose lease has run out MAX_ATTEMPTS times is marked Failed instead."""
    now = now or datetime.now(UTC)
    with Session(engine) as s:
        candidates = s.exec(
            select(AnalysisRun)
            .where(or_(AnalysisRun.status == "pending",
                       (AnalysisRun.status == "analyzing") & (AnalysisRun.lease_until < now)))
            .order_by(AnalysisRun.created_at)
            .limit(5)
        ).all()  # fmt: skip
        for run in candidates:
            run_id, status, attempts = run.id, run.status, run.attempts  # before the update syncs
            claimed = s.execute(
                update(AnalysisRun)
                .where(AnalysisRun.id == run_id, AnalysisRun.status == status,
                       AnalysisRun.attempts == attempts)
                .values(status="analyzing", lease_until=now + timedelta(seconds=lease_seconds),
                        attempts=attempts + 1)
            )  # fmt: skip
            s.commit()
            if claimed.rowcount != 1:
                continue  # another worker took it
            if attempts + 1 > MAX_ATTEMPTS:
                _finish(s, s.get(AnalysisRun, run_id), "failed", "worker stopped repeatedly")
                continue
            return run_id
    return None


def _finish(s: Session, run: AnalysisRun, status: str, reason: str | None = None) -> str:
    run.status, run.failure_reason, run.finished_at = status, reason, datetime.now(UTC)
    run.lease_until = None
    s.add(run)
    s.commit()
    return status


def _report_url(settings: Settings, pr: PullRequest) -> str:
    origin = settings.dashboard_origins[0] if settings.dashboard_origins else settings.public_url
    return f"{origin}/pulls/{pr.id}"


def _post(gh, repo: Repository, pr: PullRequest, body: str) -> int:  # noqa: ANN001
    if pr.comment_id is not None and gh.update_comment(repo.full_name, pr.comment_id, body):
        return pr.comment_id
    return gh.create_comment(repo.full_name, pr.number, body)


def _is_current(s: Session, run: AnalysisRun) -> bool:
    pr = s.get(PullRequest, run.pull_request_id)
    s.refresh(pr)
    return pr.state == "open" and pr.head_sha == run.head_sha


def process(run_id: str, *, settings: Settings, engine, clerk, github) -> str:  # noqa: ANN001
    with Session(engine) as s:
        run = s.get(AnalysisRun, run_id)
        pr = s.get(PullRequest, run.pull_request_id)
        repo = s.get(Repository, pr.repository_id)
        if not _is_current(s, run):
            return _finish(s, run, "superseded")
        gh = None
        try:
            token = clerk.github_token(repo.admin_user_id)
            gh = github(token)
            clone = repo.clone_path
            fetch_branch(clone, repo.default_branch, token)
            if fetch_pull_head(clone, pr.number, token) != run.head_sha:
                return _finish(s, run, "superseded")  # GitHub has a newer head (D-117)
            results, models = repository_store(settings, repo.id)
            # shortcut: custom rules run in this process's child, as the same OS user (not D-225's
            # rule-runner container); single-tenant demo only, build D-225 before onboarding others.
            context = AnalysisContext(
                GitCliAdapter(clone),
                models=models,
                results=results,
                branch=pr.head_ref,
                rule_runner=LocalRuleRunner(),
            )
            report = AnalyzeChange().execute(repo.default_branch, run.head_sha, context)
            if not _is_current(s, run):
                return _finish(s, run, "superseded")  # moved on while we analysed (D-227)
            url = _report_url(settings, pr)
            if report.risk is None:  # no change against the merge base
                body = {"base": report.base, "head": report.head, "violations": []}
                comment = ""
            else:
                body, comment = report_body(report), render_comment(report, pr.number, url)
                pr.comment_id = _post(gh, repo, pr, comment)
                s.add(pr)
            s.add(Report(run_id=run.id, pull_request_id=pr.id,
                         risk_probability=report.risk.probability if report.risk else None,
                         risk_band=report.risk.band if report.risk else None,
                         violations=len(report.new_violations),
                         quality_category=report.quality_category or None,
                         model_type=report.risk.model_kind if report.risk else repo.model_type,
                         body=json.dumps(body), comment=comment))  # fmt: skip
            return _finish(s, run, "analyzed")
        except Exception as exc:  # noqa: BLE001 - any failure is recorded and reported (E9)
            log.exception("analysis %s failed", run.id)
            reason = f"{type(exc).__name__}: {exc}"[:500]
            if gh is not None:
                try:
                    pr.comment_id = _post(
                        gh, repo, pr, render_failed(pr.number, _report_url(settings, pr))
                    )
                    s.add(pr)
                except Exception:  # noqa: BLE001 - the Failed status is still recorded
                    log.exception("could not post the failure notice for %s", run.id)
            return _finish(s, run, "failed", reason)


def _release(engine, run_id: str) -> None:  # noqa: ANN001
    """Hand a claimed run back (the worker is stopping), so it does not wait out its lease."""
    with Session(engine) as s:
        run = s.get(AnalysisRun, run_id)
        if run is not None and run.status == "analyzing":
            run.status, run.lease_until, run.attempts = "pending", None, max(0, run.attempts - 1)
            s.add(run)
            s.commit()


def step(*, settings: Settings, engine, clerk, github) -> str | None:  # noqa: ANN001
    """One claim and analysis. Errors outside process() are logged and the loop goes on; an
    interrupt hands the run back and stops."""
    run_id = claim_next(engine, settings.lease_seconds)
    if run_id is None:  # analyses first; merges are recorded when no PR is waiting
        job_id = claim_merge_job(engine, settings.lease_seconds)
        if job_id is None:
            return None
        return record_merges(job_id, settings=settings, engine=engine, clerk=clerk, github=github)
    try:
        status = process(run_id, settings=settings, engine=engine, clerk=clerk, github=github)
    except Exception:  # noqa: BLE001 - keep serving; the lease lets the run be claimed again
        log.exception("run %s: worker error", run_id)
        return "error"
    except BaseException:
        _release(engine, run_id)
        raise
    log.info("run %s: %s", run_id, status)
    return status


# shortcut: one worker process; claims are race-safe but _finish does not check lease ownership
# and there is no per-repository fetch lock (D-217); add both before running two workers.
def run_forever(*, settings: Settings, engine, clerk, github, poll_seconds: float = 2.0) -> None:  # noqa: ANN001
    while True:
        if step(settings=settings, engine=engine, clerk=clerk, github=github) is None:
            time.sleep(poll_seconds)
