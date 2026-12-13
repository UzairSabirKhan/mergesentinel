"""Merge recording (FR13.1-FR13.4), option A of 2026-12-13.

A merged PR queues a MergeJob. The worker fetches the default branch and re-runs TrainModel,
whose replay records every integration commit not yet recorded (D-263): rebase merges as several
changes (FR13.2), the violation-edge ledger and erosion (FR13.3), the Limited-mode CDI and the
degradation state (FR13.4). It also retrains the model, as onboarding does.

shortcut: replays the whole history for each merge (about 2 minutes on httpx) and may switch the
model; replace with D-248's incremental RecordMerge.execute(tip) after the demo.
"""

import logging
from datetime import UTC, datetime, timedelta

from ms_cli.retrain_cmd import degradation_line, erosion_lines
from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.usecases.train_model import TrainingRun, TrainModel
from sqlmodel import Session, select

from ms_hosted.db import MergeJob, Repository
from ms_hosted.gitops import fetch_branch
from ms_hosted.settings import Settings
from ms_hosted.storage import repository_store

log = logging.getLogger("ms_hosted.history")


def claim_merge_job(engine, lease_seconds: int, now: datetime | None = None) -> str | None:  # noqa: ANN001
    """The oldest pending job, or a running one whose lease ran out (single worker, D-206)."""
    now = now or datetime.now(UTC)
    with Session(engine) as s:
        job = s.exec(
            select(MergeJob)
            .where((MergeJob.status == "pending")
                   | ((MergeJob.status == "running") & (MergeJob.lease_until < now)))
            .order_by(MergeJob.created_at)
        ).first()  # fmt: skip
        if job is None:
            return None
        job.status, job.attempts = "running", job.attempts + 1
        job.lease_until = now + timedelta(seconds=lease_seconds)
        s.add(job)
        s.commit()
        return job.id


def record_merges(job_id: str, *, settings: Settings, engine, clerk, github) -> str:  # noqa: ANN001, ARG001
    with Session(engine) as s:
        job = s.get(MergeJob, job_id)
        repo = s.get(Repository, job.repository_id)
        try:
            token = clerk.github_token(repo.admin_user_id)
            fetch_branch(repo.clone_path, repo.default_branch, token)
            git = GitCliAdapter(repo.clone_path)
            results, models = repository_store(settings, repo.id)
            run = TrainingRun.start("retrain", datetime.now(UTC))
            trained = TrainModel(git, models, results=results).execute(
                run, lambda: False, git.resolve(repo.default_branch)
            )
            if trained.run.status != "succeeded" or trained.history is None:
                raise RuntimeError(f"history replay failed: {trained.run.reason}")
            merges = results.history()
            erosion = "; ".join(erosion_lines(results.erosion_states(), len(merges)))
            log.info(
                "%s: Merges recorded: %d new, %d in history; %s; %s",
                repo.full_name, trained.history.merges_recorded, trained.history.total_merges,
                degradation_line(merges), erosion,
            )  # fmt: skip
            job.merges_recorded, job.status = trained.history.merges_recorded, "done"
            repo.model_type = trained.run.model_type
            s.add(repo)
        except Exception as exc:  # noqa: BLE001 - recorded; the next merge queues a new job
            log.exception("merge job %s failed", job_id)
            job.status, job.failure_reason = "failed", f"{type(exc).__name__}: {exc}"[:500]
        job.finished_at, job.lease_until = datetime.now(UTC), None
        s.add(job)
        s.commit()
        return "recorded" if job.status == "done" else "failed"
