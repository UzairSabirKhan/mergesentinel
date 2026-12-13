"""Dashboard API for the demo slice: repositories, M4 list, report page, search, M8 validation.

Every query is filtered by the caller's tenant; a resource of another tenant is a 404, so its
existence is not revealed. Lists are filtered and paged in Python (demo scale; design note).
"""

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.config import Config, load_config
from ms_core.ports.git import GitCommandError
from ms_core.usecases.validate_policy import CONFIG_FILE, ValidatePolicy
from pydantic import BaseModel
from sqlmodel import Session, select

from ms_hosted.auth import Principal, principal
from ms_hosted.db import AnalysisRun, PullRequest, Report, Repository

MAX_DRAFT_BYTES = 256 * 1024
router = APIRouter(prefix="/api")


def _session(request: Request):  # noqa: ANN202
    with Session(request.app.state.engine) as s:
        yield s


Who = Annotated[Principal, Depends(principal)]
Db = Annotated[Session, Depends(_session)]


def _repo(s: Session, who: Principal, repository_id: str) -> Repository:
    repo = s.get(Repository, repository_id)
    if repo is None or repo.tenant_id != who.tenant_id:
        raise HTTPException(404, "repository not found")
    return repo


def _latest(s: Session, pr_ids: list[str]) -> tuple[dict, dict]:
    """Latest non-superseded run and latest report per pull request."""
    runs: dict[str, AnalysisRun] = {}
    for run in s.exec(select(AnalysisRun).where(AnalysisRun.pull_request_id.in_(pr_ids))
                      .order_by(AnalysisRun.created_at)):  # fmt: skip
        if run.status != "superseded":
            runs[run.pull_request_id] = run
    reports: dict[str, Report] = {}
    for report in s.exec(select(Report).where(Report.pull_request_id.in_(pr_ids))
                         .order_by(Report.created_at)):  # fmt: skip
        reports[report.pull_request_id] = report
    return runs, reports


def _status(run: AnalysisRun | None) -> str:
    """FR4.1: Pending, Analyzed or Failed."""
    if run is None or run.status in ("pending", "analyzing"):
        return "pending"
    return run.status


def _item(pr: PullRequest, run: AnalysisRun | None, report: Report | None) -> dict:
    return {
        "id": pr.id, "number": pr.number, "title": pr.title, "author": pr.author,
        "head_ref": pr.head_ref, "base_ref": pr.base_ref, "additions": pr.additions,
        "deletions": pr.deletions, "state": pr.state, "updated_at": pr.updated_at.isoformat(),
        "risk_probability": report.risk_probability if report else None,
        "risk_band": report.risk_band if report else None,
        "violations": report.violations if report else 0,
        "quality_category": report.quality_category if report else None,
        "status": _status(run),
    }  # fmt: skip


@router.get("/repositories")
def repositories(who: Who, s: Db) -> list:
    repos = s.exec(select(Repository).where(Repository.tenant_id == who.tenant_id)
                   .order_by(Repository.full_name)).all()  # fmt: skip
    out = []
    for repo in repos:
        pr_ids = [
            p.id for p in s.exec(select(PullRequest).where(PullRequest.repository_id == repo.id))
        ]
        _, reports = _latest(s, pr_ids)
        scored = [r.risk_probability for r in reports.values() if r.risk_probability is not None]
        out.append({
            "id": repo.id, "full_name": repo.full_name, "default_branch": repo.default_branch,
            "model_type": repo.model_type, "analyzed_pull_requests": len(scored),
            "average_risk": sum(scored) / len(scored) if scored else None,
        })  # fmt: skip
    return out


@router.get("/repositories/{repository_id}/pulls")
def pulls(
    repository_id: str,
    who: Who,
    s: Db,
    q: str = Query("", max_length=200),
    band: Literal["low", "medium", "high", "critical"] | None = None,
    status: Literal["pending", "analyzed", "failed"] | None = None,
    quality: Literal["low", "medium", "high"] | None = None,
    sort: Literal["newest", "risk"] = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict:
    repo = _repo(s, who, repository_id)
    # shortcut: filters, sort and pages run in Python over all of a repository's PRs; move them
    # into SQL (D-266 report columns) before a repository has thousands of PRs.
    prs = s.exec(select(PullRequest).where(PullRequest.repository_id == repo.id)).all()
    runs, reports = _latest(s, [p.id for p in prs])
    items = [_item(p, runs.get(p.id), reports.get(p.id)) for p in prs]
    needle = q.strip().lower()
    items = [
        i for i in items
        if (not needle or needle in i["title"].lower() or needle in i["author"].lower())
        and (band is None or i["risk_band"] == band)
        and (status is None or i["status"] == status)
        and (quality is None or i["quality_category"] == quality)
    ]  # fmt: skip
    items.sort(key=lambda i: i["number"], reverse=True)  # newest first (FR4.4)
    if sort == "risk":  # stable: equal risks stay newest first; unscored last
        items.sort(key=lambda i: -1.0 if i["risk_probability"] is None else i["risk_probability"],
                   reverse=True)  # fmt: skip
    start = (page - 1) * page_size
    return {"items": items[start:start + page_size], "total": len(items), "page": page,
            "page_size": page_size}  # fmt: skip


@router.get("/pulls/{pull_id}")
def pull(pull_id: str, who: Who, s: Db) -> dict:
    pr = s.get(PullRequest, pull_id)
    if pr is None:
        raise HTTPException(404, "pull request not found")
    repo = _repo(s, who, pr.repository_id)
    runs, reports = _latest(s, [pr.id])
    run, report = runs.get(pr.id), reports.get(pr.id)
    return {
        "repository": {"id": repo.id, "full_name": repo.full_name},
        "pull_request": _item(pr, run, report) | {"head_sha": pr.head_sha},
        "status": _status(run),
        "failure_reason": run.failure_reason if run and run.status == "failed" else None,
        "analyzed_at": run.finished_at.isoformat() if run and run.finished_at else None,
        "report": json.loads(report.body) if report else None,
        "comment": report.comment if report else None,
    }


@router.get("/search")
def search(who: Who, s: Db, q: str = Query(..., min_length=1, max_length=200)) -> dict:
    needle = q.strip().lower()
    repos = s.exec(select(Repository).where(Repository.tenant_id == who.tenant_id)).all()
    by_id = {r.id: r for r in repos}
    prs = s.exec(select(PullRequest).where(PullRequest.repository_id.in_(list(by_id)))).all()
    number = needle.removeprefix("#")
    found = sorted(
        (
            p
            for p in prs
            if needle in p.title.lower() or (number.isdigit() and p.number == int(number))
        ),
        key=lambda p: -p.number,
    )[:10]  # FR2.3: by number or title
    return {
        "repositories": [{"id": r.id, "full_name": r.full_name} for r in repos
                         if needle in r.full_name.lower()][:10],
        "pull_requests": [{"id": p.id, "number": p.number, "title": p.title,
                           "repository": by_id[p.repository_id].full_name} for p in found],
    }  # fmt: skip


class Draft(BaseModel):
    path: str = "policies/architecture.apl"
    text: str


def _kind(code: str) -> str:
    if code == "E001":
        return "syntax"
    return {"E": "semantic", "W": "warning", "C": "configuration"}.get(code[:1], "semantic")


def _repository_files(repo: Repository, draft_path: str) -> tuple[Config, dict[str, str]]:
    git = GitCliAdapter(repo.clone_path)
    try:
        present = set(git.list_files(repo.default_branch))
        config = Config()
        if CONFIG_FILE in present:
            config, _ = load_config(
                git.read_file(repo.default_branch, CONFIG_FILE).decode(), CONFIG_FILE
            )
        others = {}
        for listed in config.policies:
            if listed != draft_path and listed in present:
                others[listed] = git.read_file(repo.default_branch, listed).decode(
                    "utf-8", "replace"
                )
        return config, others
    except GitCommandError, OSError, UnicodeDecodeError:
        return Config(), {}


@router.post("/repositories/{repository_id}/policy/validate")
def validate(repository_id: str, draft: Draft, who: Who,
             s: Db) -> dict:  # fmt: skip
    if len(draft.text.encode()) > MAX_DRAFT_BYTES:
        raise HTTPException(413, f"policy text is larger than {MAX_DRAFT_BYTES // 1024} KiB")
    repo = _repo(s, who, repository_id)
    config, others = _repository_files(repo, draft.path)
    issues = ValidatePolicy().execute(draft.text, draft.path, others, config)  # FR8.6: no write
    rows = [{"code": i.code, "kind": _kind(i.code), "line": i.line, "message": i.message,
             "file": i.file} for i in issues]  # fmt: skip
    summary = {k: sum(r["kind"] == k for r in rows) for k in ("syntax", "semantic", "warning",
                                                              "configuration")}  # fmt: skip
    errors = summary["syntax"] + summary["semantic"] + summary["configuration"]
    return {"passed": errors == 0, "issues": rows, "summary": summary}
