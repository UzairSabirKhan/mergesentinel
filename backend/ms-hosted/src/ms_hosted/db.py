"""Hosted tables, demo slice (a subset of Chapter 3's ER-1; D-196, D-266, D-269).

CDI history, the edge ledger and models stay in each repository's SQLite store from ms-cli
(demo-slice deviation recorded in the design note).
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel, create_engine


def _id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class Repository(SQLModel, table=True):
    __tablename__ = "repositories"
    id: str = Field(default_factory=_id, primary_key=True)
    tenant_id: str = Field(index=True)  # Clerk organization (or user) that onboarded it (D-217)
    full_name: str = Field(index=True)
    default_branch: str
    clone_path: str
    admin_user_id: str  # whose GitHub token every job uses (D-204)
    webhook_secret: str  # Fernet-sealed (D-202)
    github_hook_id: int | None = None
    model_type: str = "baseline"
    status: str = "active"
    created_at: datetime = Field(default_factory=_now)


class PrEvent(SQLModel, table=True):
    __tablename__ = "pr_events"
    __table_args__ = (UniqueConstraint("pull_request_id", "head_sha", "event_type", "action"),)
    id: str = Field(default_factory=_id, primary_key=True)
    repository_id: str = Field(foreign_key="repositories.id", index=True)
    pull_request_id: int  # GitHub's id for the pull request (D-269)
    number: int
    head_sha: str
    event_type: str
    action: str
    received_at: datetime = Field(default_factory=_now)


class PullRequest(SQLModel, table=True):
    __tablename__ = "pull_requests"
    __table_args__ = (UniqueConstraint("repository_id", "number"),)
    id: str = Field(default_factory=_id, primary_key=True)
    repository_id: str = Field(foreign_key="repositories.id", index=True)
    github_id: int
    number: int
    title: str
    author: str
    head_ref: str
    base_ref: str
    head_sha: str
    additions: int = 0
    deletions: int = 0
    state: str = "open"
    comment_id: int | None = None  # the single governance comment (FR12.1, D-244)
    updated_at: datetime = Field(default_factory=_now)


class AnalysisRun(SQLModel, table=True):
    __tablename__ = "analysis_runs"
    id: str = Field(default_factory=_id, primary_key=True)
    pull_request_id: str = Field(foreign_key="pull_requests.id", index=True)
    head_sha: str
    status: str = Field(
        default="pending", index=True
    )  # pending|analyzing|analyzed|failed|superseded
    lease_until: datetime | None = None
    attempts: int = 0
    failure_reason: str | None = None
    created_at: datetime = Field(default_factory=_now)
    finished_at: datetime | None = None


class MergeJob(SQLModel, table=True):
    """Records merges since the last recorded one by re-running TrainModel's replay (FR13.1-13.4,
    option A). One pending job per repository at a time; later merges join it (D-180)."""

    __tablename__ = "merge_jobs"
    id: str = Field(default_factory=_id, primary_key=True)
    repository_id: str = Field(foreign_key="repositories.id", index=True)
    status: str = Field(default="pending", index=True)  # pending|running|done|failed
    lease_until: datetime | None = None
    attempts: int = 0
    merges_recorded: int = 0
    failure_reason: str | None = None
    created_at: datetime = Field(default_factory=_now)
    finished_at: datetime | None = None


class Report(SQLModel, table=True):
    __tablename__ = "reports"
    id: str = Field(default_factory=_id, primary_key=True)
    run_id: str = Field(foreign_key="analysis_runs.id", index=True)
    pull_request_id: str = Field(foreign_key="pull_requests.id", index=True)
    risk_probability: float | None = None
    risk_band: str | None = None
    violations: int = 0
    quality_category: str | None = None
    model_type: str = "baseline"
    body: str = "{}"  # JSON: the full report for the report page
    comment: str = ""  # the Markdown posted to GitHub
    created_at: datetime = Field(default_factory=_now)


def make_engine(url: str):  # noqa: ANN201 - sqlalchemy Engine
    args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=args)
    SQLModel.metadata.create_all(engine)  # demo slice: no migrations yet (design note)
    return engine
