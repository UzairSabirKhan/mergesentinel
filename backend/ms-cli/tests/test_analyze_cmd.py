"""``msentinel analyze``, architecture part (Spec 01 §11; FR12.2, FR12.12, FR12.13, FR12.15,
FR12.16, FR16.1, FR16.5, FR16.8, FR16.10, FR16.11; D-117, D-169, D-184)."""

import subprocess
from pathlib import Path

import pytest

from ms_cli.main import main
from tests.conftest import Repo

POLICY = (
    'layer api = "src/api/**"\n'
    'layer service = "src/services/**"\n'
    'layer data = "src/data/**"\n'
    "allow api -> service\n"
)
CONFIG = "policies:\n  - policies/architecture.apl\n"


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    """A clone of an upstream repository, so ``origin/HEAD`` is set, on branch ``feature``."""
    upstream = Repo(tmp_path / "upstream")
    upstream.path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(upstream.path)], check=True)
    upstream.git("config", "user.name", "a")
    upstream.git("config", "user.email", "a@x")
    upstream.git("config", "receive.denyCurrentBranch", "updateInstead")
    upstream.commit(
        {
            "ms-config.yaml": CONFIG,
            "policies/architecture.apl": POLICY,
            "src/api/x.py": "from src.services import s\n",
            "src/services/s.py": "",
            "src/data/y.py": "",
            "README.md": "demo\n",
        },
        "initial",
    )
    clone = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(upstream.path), str(clone)], check=True)
    repo = Repo(clone)
    repo.git("config", "user.name", "a")
    repo.git("config", "user.email", "a@x")
    repo.git("checkout", "-q", "-b", "feature")
    monkeypatch.chdir(clone)
    return repo


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(["analyze", *argv])
    out, err = capsys.readouterr()
    return code, out, err


def test_analyze_reports_closed_layer_violation_exit_1(work: Repo, capsys) -> None:
    work.commit({"src/api/x.py": "from src.services import s\nfrom src.data import y\n"})
    code, out, _ = run(capsys)
    assert code == 1
    assert "closed:api src/api/x.py -> src/data/y.py" in out
    assert "New violations: 1" in out


def test_existing_edge_not_reported(work: Repo, capsys) -> None:
    work.commit({"src/api/x.py": "from src.services import s\nfrom src.data import y\n"})
    work.git("checkout", "-q", "main")
    work.git("merge", "-q", "--ff-only", "feature")
    work.git("push", "-q", "origin", "main")
    work.git("fetch", "-q", "origin")
    work.git("checkout", "-q", "-b", "next")
    work.commit({"src/api/z.py": "from src.services import s\n"})
    code, out, _ = run(capsys)
    assert code == 0
    assert "New violations: 0" in out


def test_no_supported_file_changes_exit_0(work: Repo, capsys) -> None:
    work.commit({"README.md": "changed\n"})
    code, out, _ = run(capsys)
    assert code == 0
    assert "New violations: 0" in out
    assert "Change Impact Score: 0.000" in out


def test_no_commits_beyond_merge_base(work: Repo, capsys) -> None:
    code, out, _ = run(capsys)
    assert (code, out) == (0, "no changes to analyse\n")


def test_shallow_clone_refused_exit_2(work: Repo, tmp_path: Path, capsys, monkeypatch) -> None:
    shallow = tmp_path / "shallow"
    upstream = tmp_path / "upstream"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", f"file://{upstream}", str(shallow)], check=True
    )
    monkeypatch.chdir(shallow)
    code, out, err = run(capsys)
    assert code == 2
    assert out == ""
    assert "shallow" in err


def test_no_origin_head_exit_2(work: Repo, capsys) -> None:
    work.git("remote", "set-head", "origin", "-d")
    code, _, err = run(capsys)
    assert code == 2
    assert "default branch unknown; pass --base" in err


def test_base_override(work: Repo, capsys) -> None:
    work.git("remote", "set-head", "origin", "-d")
    work.commit({"src/api/x.py": "from src.data import y\n"})
    code, out, _ = run(capsys, "--base", "main")
    assert code == 1
    assert "closed:api" in out


def test_uncommitted_changes_warning(work: Repo, capsys) -> None:
    work.commit({"README.md": "x\n"})
    (work.path / "src/api/x.py").write_text("from src.data import y\n")
    code, _, err = run(capsys)
    assert code == 0
    assert "uncommitted changes are not analysed" in err


def test_changed_policy_file_validated_reported_not_applied(work: Repo, capsys) -> None:
    work.commit(
        {
            "policies/architecture.apl": POLICY + "allow api -> data\ndeny api -> nowhere\n",
            "src/api/x.py": "from src.data import y\n",
        }
    )
    code, out, _ = run(capsys)
    assert code == 1
    assert "closed:api src/api/x.py -> src/data/y.py" in out
    assert "Policy files changed in this PR; current policies were applied" in out
    assert "policies/architecture.apl:6: E003 undeclared layer 'nowhere'" in out


def test_missing_policy_file_C003_and_builtins_still_run(work: Repo, capsys) -> None:
    work.git("checkout", "-q", "main")
    work.commit({"ms-config.yaml": "policies: [policies/gone.apl]\n"}, "config")
    work.git("push", "-q", "origin", "main")
    work.git("fetch", "-q", "origin")
    work.git("checkout", "-q", "-b", "cyc")
    work.commit(
        {"src/data/y.py": "from src.api import x\n", "src/api/x.py": "from src.data import y\n"}
    )
    code, out, _ = run(capsys)
    assert "ms-config.yaml:1: C003 policy file not found: policies/gone.apl" in out
    assert "builtin:cycle" in out
    assert code == 1


def test_config_error_has_line_and_other_analyses_complete(work: Repo, capsys) -> None:
    work.git("checkout", "-q", "main")
    work.commit({"ms-config.yaml": CONFIG + "rules:\n  colour: red\n"}, "config")
    work.git("push", "-q", "origin", "main")
    work.git("fetch", "-q", "origin")
    work.git("checkout", "-q", "-b", "two")
    work.commit({"src/api/x.py": "from src.data import y\n"})
    code, out, _ = run(capsys)
    assert "ms-config.yaml:4: C002 unknown key 'rules.colour' (ignored)" in out
    assert "closed:api" in out
    assert code == 1


def test_missing_config_uses_defaults_and_builtins(work: Repo, capsys) -> None:
    work.commit(
        {"src/data/y.py": "from src.api import x\n", "src/api/x.py": "from src.data import y\n"}
    )
    work.git("checkout", "-q", "main")
    work.git("rm", "-q", "ms-config.yaml")
    work.git("commit", "-q", "-m", "no config")
    work.git("push", "-q", "origin", "main")
    work.git("fetch", "-q", "origin")
    work.git("checkout", "-q", "feature")
    work.git("rebase", "-q", "origin/main")
    code, out, _ = run(capsys)
    assert "builtin:cycle" in out
    assert "closed:api" not in out
    assert code == 1


def test_analyze_twice_identical_output(work: Repo, capsys) -> None:
    work.commit(
        {
            "src/api/x.py": "from src.data import y\nimport requests\n",
            "src/services/s.py": "from src.data import y\n",
            "src/data/y.py": "from src.services import s\n",
        }
    )
    first = run(capsys)
    second = run(capsys)
    assert first == second
    assert first[0] == 1
