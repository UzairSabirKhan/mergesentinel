"""Load e2e/test-data/seed.json into a fresh database and policy repository before a test run.

Run by the API web server command in playwright.config.js, so every run starts from the same
data. Writes only under E2E_DATA_DIR (default e2e/.e2e-data); never touches the demo database.

Environment:
  DATABASE_URL     the database the API under test uses (sqlite:///<path>)
  MS_FERNET_KEY    the key the API under test uses, to seal the webhook secret
  E2E_ORG_ID       the Clerk organization of the test user: tenant "test-org" in seed.json
  E2E_DATA_DIR     where the database and the bare policy repository go
"""

import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ms_hosted.db import AnalysisRun, PullRequest, Report, Repository, make_engine
from ms_hosted.secrets import SecretBox
from sqlmodel import Session

E2E = Path(__file__).resolve().parent.parent
SEED = json.loads((E2E / "test-data" / "seed.json").read_text())

CONFIG = "policies:\n  - policies/architecture.apl\nrules:\n  default_deny_severity: high\n"
POLICY = (
    "# httpx layering, from its package structure: the client sits on top of the transports.\n"
    'layer api        = "httpx/_api.py"\n'
    'layer client     = "httpx/_client.py"\n'
    'layer transports = "httpx/_transports/**"\n'
    "deny transports -> client severity high\n"
    "deny transports -> api severity critical\n"
)
BASE_TIME = datetime(2026, 12, 16, 5, 0, tzinfo=UTC)


def _require(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        sys.exit(f"seed: {name} is not set")
    return value


def _policy_repository(data_dir: Path) -> Path:
    """A bare repository whose default branches hold ms-config.yaml and the policy file."""
    source, bare = data_dir / "policy-source", data_dir / "policy.git"
    source.mkdir(parents=True)
    (source / "policies").mkdir()
    (source / "ms-config.yaml").write_text(CONFIG)
    (source / "policies" / "architecture.apl").write_text(POLICY)
    env = {**os.environ, "GIT_AUTHOR_NAME": "e2e", "GIT_AUTHOR_EMAIL": "e2e@example.invalid",
           "GIT_COMMITTER_NAME": "e2e", "GIT_COMMITTER_EMAIL": "e2e@example.invalid"}  # fmt: skip

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(source), *args], env=env, check=True, capture_output=True)

    git("init", "-q", "-b", "master")
    git("add", "-A")
    git("commit", "-q", "-m", "Policies for the e2e tests")
    git("branch", "main")  # the second repository's default branch
    subprocess.run(["git", "clone", "-q", "--bare", str(source), str(bare)], check=True)
    return bare


def _body(pr: dict) -> dict:
    """The report page JSON (the shape of ms_hosted.comment.report_body)."""
    contributions = pr.get("contributions") or [["lines_added", pr["additions"], -1.2]]
    cdi = pr.get("cdi")
    return {
        "base": "0" * 40,
        "head": f"{pr['number']:040d}",
        "risk": {
            "probability": pr["risk"], "band": pr["band"], "model_kind": "baseline",
            "model_version": "baseline-v2", "retraining_needed": False,
            "contributions": [{"feature": f, "value": v, "contribution": c}
                              for f, v, c in contributions],
        },
        "change_impact": pr.get("changeImpact", {"score": 0.2, "direct": 1, "indirect": 3,
                                                  "modules": 1}),
        "violations": pr.get("violations", []),
        "cdi": None if cdi is None else {"value": cdi["value"], "mode": "limited",
                                         "provisional": True, "components": cdi["components"]},
        "cdi_unavailable": None if cdi else "Fewer than 30 recorded merges, so no CDI yet.",
        "quality_category": pr["quality"],
        "config_issues": [],
        "policy_files_changed": False,
        "changed_policy_issues": [],
        "custom_rules": [],
        "skipped_files": [],
        "changed_files": [],
    }  # fmt: skip


def _fillers(repo: dict) -> list[dict]:
    spec = repo.get("fillers")
    if not spec:
        return []
    authors = ("UzairSabirKhan", "momin-ahmad")
    return [
        {
            "id": f"e2e0000000000000000000000000f{n:03d}", "number": n,
            "title": f"{spec['titlePrefix']} {n:02d}", "author": authors[n % 2],
            "head": f"chore/maintenance-{n:02d}", "additions": n, "deletions": 1,
            "status": "analyzed", "risk": spec["risk"], "band": spec["band"],
            "quality": spec["quality"], "violations": [],
        }
        for n in range(spec["from"], spec["to"] + 1)
    ]  # fmt: skip


def main() -> None:
    database_url = _require("DATABASE_URL")
    box = SecretBox(_require("MS_FERNET_KEY"))
    tenants = {"test-org": _require("E2E_ORG_ID"), "other": SEED["otherTenant"]}
    data_dir = Path(os.environ.get("E2E_DATA_DIR", E2E / ".e2e-data")).resolve()
    shutil.rmtree(data_dir, ignore_errors=True)
    data_dir.mkdir(parents=True)
    if database_url.startswith("sqlite:///"):
        Path(database_url.removeprefix("sqlite:///")).unlink(missing_ok=True)
    clone = _policy_repository(data_dir)
    engine = make_engine(database_url)
    count = 0
    with Session(engine) as s:
        for repo in SEED["repositories"]:
            s.add(Repository(
                id=repo["id"], tenant_id=tenants[repo["tenant"]], full_name=repo["fullName"],
                default_branch=repo["defaultBranch"], clone_path=str(clone),
                admin_user_id="user_e2e_admin", webhook_secret=box.seal(SEED["webhookSecret"]),
                model_type=repo["modelType"],
            ))  # fmt: skip
            for pr in repo["pullRequests"] + _fillers(repo):
                when = BASE_TIME + timedelta(minutes=pr["number"])
                s.add(PullRequest(
                    id=pr["id"], repository_id=repo["id"], github_id=pr["number"],
                    number=pr["number"], title=pr["title"], author=pr["author"],
                    head_ref=pr["head"], base_ref=repo["defaultBranch"],
                    head_sha=f"{pr['number']:040d}", additions=pr["additions"],
                    deletions=pr["deletions"], updated_at=when,
                ))  # fmt: skip
                run = AnalysisRun(
                    pull_request_id=pr["id"], head_sha=f"{pr['number']:040d}",
                    status=pr["status"], failure_reason=pr.get("failureReason"),
                    created_at=when, finished_at=None if pr["status"] == "pending" else when,
                )  # fmt: skip
                s.add(run)
                if pr["status"] == "analyzed":
                    s.add(Report(
                        run_id=run.id, pull_request_id=pr["id"], risk_probability=pr["risk"],
                        risk_band=pr["band"], violations=len(pr["violations"]),
                        quality_category=pr["quality"], body=json.dumps(_body(pr)),
                        comment="(seeded)", created_at=when,
                    ))  # fmt: skip
                count += 1
        s.commit()
    print(f"seed: {len(SEED['repositories'])} repositories, {count} pull requests in {data_dir}")


if __name__ == "__main__":
    main()
