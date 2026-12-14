"""Worker: claim with a lease, analyse the PR head, one comment created then updated (FR12.1,
FR12.2, FR12.14; D-117, D-172, D-206, D-215, D-227, D-244)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlmodel import Session, select

from ms_hosted import worker
from ms_hosted.db import AnalysisRun, PullRequest, Report, make_engine
from ms_hosted.onboard import onboard
from ms_hosted.secrets import SecretBox
from ms_hosted.settings import Settings
from tests.gitrepo import source_repo
from tests.test_onboard import FakeClerk, FakeGitHub


class CommentingGitHub(FakeGitHub):
    def __init__(self) -> None:
        super().__init__()
        self.comments: dict[int, str] = {}
        self.deleted: set[int] = set()
        self.calls: list[str] = []

    def create_comment(self, full_name: str, number: int, body: str) -> int:
        self.calls.append("create")
        comment_id = 100 + len(self.comments)
        self.comments[comment_id] = body
        return comment_id

    def update_comment(self, full_name: str, comment_id: int, body: str) -> bool:
        self.calls.append("update")
        if comment_id in self.deleted:
            return False
        self.comments[comment_id] = body
        return True


@pytest.fixture
def world(tmp_path: Path):
    source, head = source_repo(tmp_path)
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'h.db'}",
        data_dir=tmp_path / "data",
        public_url="https://demo.example",
        dashboard_origins=("https://dash.example",),
    )
    engine = make_engine(settings.database_url)
    box = SecretBox(SecretBox.new_key())
    gh = CommentingGitHub()
    result = onboard(
        "demo/app",
        "user_1",
        "org_1",
        settings=settings,
        engine=engine,
        box=box,
        clerk=FakeClerk(),
        github=lambda t: gh,
        clone_url=str(source),
    )
    with Session(engine) as s:
        pr = PullRequest(
            repository_id=result.repository_id,
            github_id=11,
            number=3,
            title="Call data from api",
            author="uzair",
            head_ref="feature",
            base_ref="master",
            head_sha=head,
        )
        s.add(pr)
        s.commit()
        s.refresh(pr)
        pr_id = pr.id

    class World:
        pass

    w = World()
    w.settings, w.engine, w.gh, w.head, w.pr_id = settings, engine, gh, head, pr_id
    w.source = source

    def new_run(sha: str = head) -> str:
        with Session(engine) as s:
            run = AnalysisRun(pull_request_id=pr_id, head_sha=sha)
            s.add(run)
            s.commit()
            return run.id

    def process(run_id: str) -> str:
        return worker.process(
            run_id, settings=settings, engine=engine, clerk=FakeClerk(), github=lambda t: gh
        )

    w.new_run, w.process = new_run, process
    return w


def _run(world, run_id: str) -> AnalysisRun:
    with Session(world.engine) as s:
        return s.get(AnalysisRun, run_id)


def test_claim_is_exclusive_until_the_lease_expires(world) -> None:
    run_id = world.new_run()
    now = datetime.now(UTC)
    assert worker.claim_next(world.engine, 600, now) == run_id
    assert worker.claim_next(world.engine, 600, now) is None
    assert worker.claim_next(world.engine, 600, now + timedelta(seconds=601)) == run_id
    assert _run(world, run_id).attempts == 2


@pytest.mark.atc("ATC-02")
def test_analysis_posts_one_comment_in_figure_order(world) -> None:
    run_id = world.new_run()
    assert world.process(run_id) == "analyzed"
    assert world.gh.calls == ["create"]
    body = next(iter(world.gh.comments.values()))
    order = [
        "## MergeSentinel report — PR #3",
        "**Risk:",
        "Top factors:",
        "**Change Impact Score:",
        "**New violations (1)**",
        "| File | Rule | Severity |",
        "**CDI delta:",
        "**PR Quality Category:",
        "**Summary:**",
        "MergeSentinel reports findings only. It does not block or approve merges.",
    ]
    positions = [body.index(text) for text in order]
    assert positions == sorted(positions)
    assert "`src/api/x.py:1`" in body and "`deny:api->data`" in body
    assert "https://dash.example/pulls/" in body  # the full report is one click away (UI-8)
    with Session(world.engine) as s:
        report = s.exec(select(Report)).one()
        pr = s.get(PullRequest, world.pr_id)
    assert (report.violations, report.run_id, pr.comment_id) == (1, run_id, 100)
    assert report.risk_band in {"low", "medium", "high"} and report.quality_category
    assert json.loads(report.body)["violations"][0]["rule_id"] == "deny:api->data"
    assert _run(world, run_id).status == "analyzed"


@pytest.mark.atc("ATC-03")
def test_reanalysis_updates_the_same_comment(world) -> None:
    world.process(world.new_run())
    world.process(world.new_run())
    assert world.gh.calls == ["create", "update"] and list(world.gh.comments) == [100]


def test_deleted_comment_is_posted_again(world) -> None:
    world.process(world.new_run())
    world.gh.deleted.add(100)
    world.process(world.new_run())
    assert world.gh.calls == ["create", "update", "create"]
    with Session(world.engine) as s:
        assert s.get(PullRequest, world.pr_id).comment_id == 101


@pytest.mark.atc("ATC-13")
def test_stale_run_is_superseded_without_a_comment(world) -> None:
    run_id = world.new_run(sha="b" * 40)  # the PR has moved on since this run was queued
    assert world.process(run_id) == "superseded"
    assert world.gh.calls == [] and _run(world, run_id).status == "superseded"


@pytest.mark.atc("ATC-12")
def test_failure_marks_failed_and_posts_notice(world, monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("analyser crashed")

    monkeypatch.setattr(worker.AnalyzeChange, "execute", boom)
    run_id = world.new_run()
    assert world.process(run_id) == "failed"
    run = _run(world, run_id)
    assert run.status == "failed" and "analyser crashed" in run.failure_reason
    body = next(iter(world.gh.comments.values()))
    assert "Analysis failed" in body and "does not block" in body


def test_paths_cannot_break_the_table_or_mention_users() -> None:
    from ms_hosted.comment import cell

    assert cell("a|b`@x") == "`a\\|b'@x`"


def test_run_that_keeps_losing_its_lease_fails(world) -> None:
    run_id = world.new_run()
    now = datetime.now(UTC)
    for i in range(worker.MAX_ATTEMPTS):  # three claims succeed, the fourth fails it
        assert worker.claim_next(world.engine, 1, now + timedelta(seconds=10 * i)) == run_id
    assert worker.claim_next(world.engine, 1, now + timedelta(seconds=100)) is None
    run = _run(world, run_id)
    assert run.status == "failed" and run.failure_reason == "worker stopped repeatedly"


def test_control_characters_cannot_leave_the_code_span() -> None:
    """Review I1: a lone CR ends a line in CommonMark."""
    from ms_hosted.comment import cell

    out = cell("src/z\r@octocat ![x](https://e.example).py\x00\x1b")
    assert "\r" not in out and "\x00" not in out and "\x1b" not in out
    assert out.startswith("`") and out.endswith("`") and out.count("`") == 2


def test_failure_notice_does_not_promise_a_retry_button() -> None:
    from ms_hosted.comment import render_failed

    text = render_failed(3, "https://d/pulls/x")
    assert "retry" not in text.lower() and "push a new commit" in text.lower()


def test_worker_step_survives_errors_and_releases_on_interrupt(world, monkeypatch) -> None:
    run_id = world.new_run()

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(worker, "process", interrupted)
    with pytest.raises(KeyboardInterrupt):
        worker.step(settings=world.settings, engine=world.engine, clerk=None, github=None)
    run = _run(world, run_id)
    assert (run.status, run.lease_until) == ("pending", None)  # Ctrl+C does not strand the PR

    def broken(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(worker, "process", broken)
    assert worker.step(settings=world.settings, engine=world.engine, clerk=None, github=None) == (
        "error"
    )


def test_lease_seconds_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("MS_LEASE_SECONDS", "90")
    assert Settings.from_env().lease_seconds == 90


def test_comment_stays_under_githubs_limit_worst_first() -> None:
    """D-174: within 65,536 characters, violations by severity, then 'and N more'."""
    from ms_core.domain.policy.violation import Violation

    from ms_hosted.comment import MAX_COMMENT, violation_rows

    many = [
        Violation("deny:a->b", f"src/{'x' * 80}/{i}.py", "t", "low", i, "m", "f")
        for i in range(2000)
    ]
    many.append(Violation("deny:a->b", "src/worst.py", "t", "critical", 1, "m", "f"))
    rows = violation_rows(many, budget=MAX_COMMENT - 2000)
    assert len("\n".join(rows)) <= MAX_COMMENT - 2000
    assert "critical" in rows[2].lower() and "worst.py" in rows[2]
    assert rows[-1].startswith("…and ") and rows[-1].endswith(" more")


def _merge_job(world) -> str:
    from ms_hosted.db import MergeJob

    with Session(world.engine) as s:
        repo_id = s.get(PullRequest, world.pr_id).repository_id
        job = MergeJob(repository_id=repo_id)
        s.add(job)
        s.commit()
        return job.id


@pytest.mark.atc("ATC-28")
def test_merge_job_records_the_new_merge(world, caplog) -> None:
    """FR13.1-13.4: the merged commit is fetched and recorded with its CDI, and degradation and
    erosion are recomputed; the summary is the CLI's own wording."""
    import logging

    from ms_hosted.db import MergeJob
    from ms_hosted.storage import repository_store
    from tests.gitrepo import commit

    commit(
        world.source,
        {"src/data/z.py": "def z():\n    return 3\n"},
        "Add z",
        "2024-01-05T00:00:00+00:00",
    )
    job_id = _merge_job(world)
    caplog.set_level(logging.INFO, logger="ms_hosted")
    assert (
        worker.step(
            settings=world.settings,
            engine=world.engine,
            clerk=FakeClerk(),
            github=lambda t: world.gh,
        )
        == "recorded"
    )
    with Session(world.engine) as s:
        job = s.get(MergeJob, job_id)
        repo_id = s.get(PullRequest, world.pr_id).repository_id
    assert (job.status, job.merges_recorded) == ("done", 1)
    results, _ = repository_store(world.settings, repo_id)
    assert len(results.history()) == 4
    assert "Merges recorded: 1 new, 4 in history" in caplog.text
    assert "Degradation (30 days)" in caplog.text and "Erosion (30 days)" in caplog.text


def test_analyses_go_before_merge_jobs(world) -> None:
    _merge_job(world)
    world.new_run()
    assert (
        worker.step(
            settings=world.settings,
            engine=world.engine,
            clerk=FakeClerk(),
            github=lambda t: world.gh,
        )
        == "analyzed"
    )
