"""Dashboard API: Clerk session tokens, tenant scoping, M4 list, report, search, M8 validation
(FR2.x search UI-10, FR4.1-4.6, FR5.1, FR8.2-8.6, FR15.9 as assumed; D-217)."""

import json
import subprocess
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session

from ms_hosted.app import create_app
from ms_hosted.auth import verify
from ms_hosted.db import AnalysisRun, PullRequest, Report, Repository, make_engine
from ms_hosted.secrets import SecretBox
from ms_hosted.settings import Settings
from tests.gitrepo import source_repo

PARTY = "http://localhost:3000"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_PEM = (
    KEY.public_key()
    .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    .decode()
)


def token(
    sub: str = "user_1", org: str | None = "org_1", azp: str = PARTY, key=KEY, **extra
) -> str:
    now = int(time.time())
    claims = {"sub": sub, "azp": azp, "iat": now, "nbf": now - 5, "exp": now + 60, **extra}
    if org:
        claims["o"] = {"id": org, "rol": "admin", "slg": "acme"}
    return jwt.encode(claims, key, algorithm="RS256")


def auth(**kwargs) -> dict:
    return {"Authorization": f"Bearer {token(**kwargs)}"}


@pytest.fixture
def api(tmp_path: Path):
    source, _ = source_repo(tmp_path)
    clone = tmp_path / "clone.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(source), str(clone)], check=True)
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'h.db'}",
        data_dir=tmp_path,
        clerk_jwt_key=PUBLIC_PEM,
        clerk_authorized_parties=(PARTY,),
    )
    engine = make_engine(settings.database_url)
    box = SecretBox(SecretBox.new_key())
    ids = {}
    with Session(engine) as s:
        mine = Repository(
            tenant_id="org_1",
            full_name="acme/core-api",
            default_branch="master",
            clone_path=str(clone),
            admin_user_id="user_1",
            webhook_secret="x",
        )
        theirs = Repository(
            tenant_id="org_2",
            full_name="other/secret",
            default_branch="master",
            clone_path=str(clone),
            admin_user_id="user_9",
            webhook_secret="x",
        )
        s.add_all([mine, theirs])
        s.commit()
        ids["repo"], ids["other_repo"] = mine.id, theirs.id
        rows = [  # number, title, author, band, prob, violations, quality, status
            (1, "Add retries to transport", "uzair", "low", 0.10, 0, "low", "analyzed"),
            (2, "Call data from api", "momin", "high", 0.80, 2, "high", "analyzed"),
            (3, "Tidy README", "uzair", None, None, 0, None, "pending"),
            (4, "Break the build", "momin", None, None, 0, None, "failed"),
        ]
        for n, title, author, band, prob, viol, quality, status in rows:
            pr = PullRequest(
                repository_id=mine.id,
                github_id=n,
                number=n,
                title=title,
                author=author,
                head_ref=f"f{n}",
                base_ref="master",
                head_sha=f"{n}" * 40,
                additions=n * 10,
                deletions=n,
            )
            s.add(pr)
            s.commit()
            ids[n] = pr.id
            run = AnalysisRun(pull_request_id=pr.id, head_sha=pr.head_sha, status=status)
            s.add(run)
            s.commit()
            if status == "analyzed":
                body = {"risk": {"probability": prob, "band": band}, "violations": [{}] * viol}
                s.add(
                    Report(
                        run_id=run.id,
                        pull_request_id=pr.id,
                        risk_probability=prob,
                        risk_band=band,
                        violations=viol,
                        quality_category=quality,
                        body=json.dumps(body),
                        comment="c",
                    )
                )
        other_pr = PullRequest(
            repository_id=theirs.id,
            github_id=99,
            number=9,
            title="Call data from api (other tenant)",
            author="eve",
            head_ref="x",
            base_ref="master",
            head_sha="9" * 40,
        )
        s.add(other_pr)
        s.commit()
        ids["other_pr"] = other_pr.id
    client = TestClient(create_app(settings, engine=engine, box=box))
    client.ids = ids
    return client


@pytest.mark.atc("ATC-51")
def test_requests_without_a_valid_session_are_refused(api) -> None:
    url = "/api/repositories"
    assert api.get(url).status_code == 401
    assert api.get(url, headers={"Authorization": "Bearer nonsense"}).status_code == 401
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert api.get(url, headers=auth(key=other_key)).status_code == 401
    assert api.get(url, headers=auth(azp="https://evil.example")).status_code == 401
    expired = jwt.encode(
        {"sub": "user_1", "azp": PARTY, "exp": int(time.time()) - 60}, KEY, algorithm="RS256"
    )
    assert api.get(url, headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    assert api.get(url, headers=auth()).status_code == 200


@pytest.mark.parametrize(
    ("claims", "reason"),
    [
        ({"exp": -60}, "ExpiredSignatureError"),
        ({"nbf": 60, "iat": 60}, "ImmatureSignatureError"),
    ],
)
def test_a_refused_session_logs_which_check_failed(caplog, claims, reason) -> None:
    now = int(time.time())
    shifted = {k: now + v for k, v in claims.items()}
    bad = token(**shifted)
    with caplog.at_level("WARNING", logger="ms_hosted.auth"), pytest.raises(HTTPException) as e:
        verify(bad, PUBLIC_PEM, (PARTY,))
    assert e.value.detail == "invalid session"  # the client still learns nothing more
    assert reason in caplog.text
    assert bad not in caplog.text


@pytest.mark.atc("ATC-52")
def test_repositories_are_scoped_to_the_tokens_organization(api) -> None:
    body = api.get("/api/repositories", headers=auth()).json()
    assert [r["full_name"] for r in body] == ["acme/core-api"]
    assert body[0]["analyzed_pull_requests"] == 2 and body[0]["average_risk"] == pytest.approx(0.45)
    assert api.get("/api/repositories", headers=auth(org="org_2")).json()[0]["full_name"] == (
        "other/secret"
    )
    assert api.get("/api/repositories", headers=auth(sub="user_7", org=None)).json() == []
    assert (
        api.get(f"/api/repositories/{api.ids['other_repo']}/pulls", headers=auth()).status_code
        == 404
    )
    assert api.get(f"/api/pulls/{api.ids['other_pr']}", headers=auth()).status_code == 404


def _numbers(api, **params) -> list[int]:
    response = api.get(f"/api/repositories/{api.ids['repo']}/pulls", params=params, headers=auth())
    assert response.status_code == 200, response.text
    return [p["number"] for p in response.json()["items"]]


@pytest.mark.atc("ATC-53")
def test_pull_list_fields_filters_sort_and_pages(api) -> None:
    url = f"/api/repositories/{api.ids['repo']}/pulls"
    first = api.get(url, headers=auth()).json()
    item = next(p for p in first["items"] if p["number"] == 2)
    assert {
        k: item[k]
        for k in (
            "title",
            "author",
            "head_ref",
            "base_ref",
            "additions",
            "deletions",
            "risk_probability",
            "risk_band",
            "violations",
            "quality_category",
            "status",
        )
    } == {
        "title": "Call data from api",
        "author": "momin",
        "head_ref": "f2",
        "base_ref": "master",
        "additions": 20,
        "deletions": 2,
        "risk_probability": 0.8,
        "risk_band": "high",
        "violations": 2,
        "quality_category": "high",
        "status": "analyzed",
    }
    assert first["total"] == 4
    assert _numbers(api) == [4, 3, 2, 1]  # newest first by default
    assert _numbers(api, sort="risk") == [2, 1, 4, 3]  # unscored last
    assert _numbers(api, q="UZAIR") == [3, 1]  # title or author, case-insensitive
    assert _numbers(api, q="data") == [2]
    assert _numbers(api, band="high") == [2]
    assert _numbers(api, status="pending") == [3]
    assert _numbers(api, status="failed") == [4]
    assert _numbers(api, quality="low") == [1]
    assert _numbers(api, page=2, page_size=3) == [1]
    assert api.get(url, params={"sort": "drop table"}, headers=auth()).status_code == 422
    assert api.get(url, params={"page_size": 1000}, headers=auth()).status_code == 422


@pytest.mark.atc("ATC-54")
def test_report_page_data(api) -> None:
    body = api.get(f"/api/pulls/{api.ids[2]}", headers=auth()).json()
    assert body["pull_request"]["number"] == 2 and body["status"] == "analyzed"
    assert body["repository"]["full_name"] == "acme/core-api"
    assert body["report"]["risk"]["band"] == "high"
    pending = api.get(f"/api/pulls/{api.ids[3]}", headers=auth()).json()
    assert pending["status"] == "pending" and pending["report"] is None


@pytest.mark.atc("ATC-56")
def test_search_finds_pulls_by_title_and_repositories_by_name_in_tenant_only(api) -> None:
    body = api.get("/api/search", params={"q": "data"}, headers=auth()).json()
    assert [p["number"] for p in body["pull_requests"]] == [2]
    assert (
        api.get("/api/search", params={"q": "core"}, headers=auth()).json()["repositories"][0][
            "full_name"
        ]
        == "acme/core-api"
    )
    assert api.get("/api/search", params={"q": "secret"}, headers=auth()).json() == {
        "repositories": [],
        "pull_requests": [],
    }


def _validate(api, text: str, path: str = "policies/architecture.apl"):
    return api.post(
        f"/api/repositories/{api.ids['repo']}/policy/validate",
        json={"path": path, "text": text},
        headers=auth(),
    )


@pytest.mark.atc("ATC-57")
def test_policy_validation_passes_a_valid_draft(api) -> None:
    good = 'layer api = "src/api/**"\nlayer data = "src/data/**"\ndeny api -> data severity high\n'
    body = _validate(api, good).json()
    assert body == {
        "passed": True,
        "issues": [],
        "summary": {"syntax": 0, "semantic": 0, "warning": 0, "configuration": 0},
    }


@pytest.mark.atc("ATC-58")
def test_policy_validation_reports_errors_by_type_and_line(api) -> None:
    bad = 'layer api = "src/api/**"\ndeny api -> nowhere severity high\nlayr x\n'
    body = _validate(api, bad).json()
    assert body["passed"] is False
    kinds = {i["kind"] for i in body["issues"]}
    assert "syntax" in kinds and all(i["line"] >= 1 for i in body["issues"])
    assert body["summary"]["syntax"] >= 1
    assert sum(body["summary"].values()) == len(body["issues"])


@pytest.mark.atc("ATC-59")
def test_policy_validation_writes_nothing(api, tmp_path) -> None:
    clone = Path(api.app.state.engine.url.database).parent / "clone.git"
    before = subprocess.run(
        ["git", "-C", str(clone), "rev-parse", "master"], capture_output=True, text=True
    ).stdout
    _validate(api, "deny a -> b\n")
    after = subprocess.run(
        ["git", "-C", str(clone), "rev-parse", "master"], capture_output=True, text=True
    ).stdout
    assert before == after  # FR8.6: validated text is not saved


def test_policy_validation_rejects_oversized_drafts(api) -> None:
    assert _validate(api, "#" * 300_000).status_code == 413


@pytest.mark.atc("ATC-60")
def test_critical_band_is_a_filter_value(api) -> None:
    """D-048/D-189: four bands; the core emits 'critical' at >= 0.85."""
    assert _numbers(api, band="critical") == []


@pytest.mark.atc("ATC-55")
def test_search_finds_pull_requests_by_number(api) -> None:
    """FR2.3: by number or title."""
    for q in ("2", "#2"):
        body = api.get("/api/search", params={"q": q}, headers=auth()).json()
        assert [p["number"] for p in body["pull_requests"]] == [2], q
