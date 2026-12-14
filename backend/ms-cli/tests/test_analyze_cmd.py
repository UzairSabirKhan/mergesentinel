"""``msentinel analyze``, architecture part (Spec 01 §11; FR12.2, FR12.12, FR12.13, FR12.15,
FR12.16, FR16.1, FR16.5, FR16.8, FR16.10, FR16.11; D-117, D-169, D-184)."""

import subprocess
from pathlib import Path

import pytest

from ms_cli.main import main
from tests.conftest import CONFIG, POLICY, Repo


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(["analyze", *argv])
    out, err = capsys.readouterr()
    return code, out, err


def test_analyze_reports_closed_layer_violation_exit_1(work: Repo, capsys) -> None:
    work.commit({"src/api/x.py": "from src.services import s\nfrom src.data import y\n"})
    code, out, _ = run(capsys)
    assert code == 1
    assert "closed:api" in out and "src/api/x.py -> src/data/y.py" in out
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
    assert "Change Impact Score: 0.00" in out


def test_no_commits_beyond_merge_base(work: Repo, capsys) -> None:
    code, out, _ = run(capsys)
    assert (code, out) == (0, "no changes to analyse\n")


@pytest.mark.atc("ATC-47")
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


@pytest.mark.atc("ATC-50")
def test_uncommitted_changes_warning(work: Repo, capsys) -> None:
    work.commit({"README.md": "x\n"})
    (work.path / "src/api/x.py").write_text("from src.data import y\n")
    code, _, err = run(capsys)
    assert code == 0
    assert "uncommitted changes are not analysed" in err


@pytest.mark.atc("ATC-15")
def test_changed_policy_file_validated_reported_not_applied(work: Repo, capsys) -> None:
    work.commit(
        {
            "policies/architecture.apl": POLICY + "allow api -> data\ndeny api -> nowhere\n",
            "src/api/x.py": "from src.data import y\n",
        }
    )
    code, out, _ = run(capsys)
    assert code == 1
    assert "closed:api" in out and "src/api/x.py -> src/data/y.py" in out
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


@pytest.mark.atc("ATC-11")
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


@pytest.mark.atc("ATC-10")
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


# --- final-review regressions and spec-named tests -------------------------------------------


def _advance_main(work: Repo, files: dict[str, str]) -> None:
    """Commit on main, push, fetch, and return to the feature branch."""
    branch = work.git("rev-parse", "--abbrev-ref", "HEAD")
    work.git("checkout", "-q", "main")
    work.commit(files, "main moves on")
    work.git("push", "-q", "origin", "main")
    work.git("fetch", "-q", "origin")
    work.git("checkout", "-q", branch)


@pytest.mark.atc("ATC-14")
def test_policies_read_at_merge_base_not_head(work: Repo, capsys) -> None:
    work.commit({"src/api/x.py": "from src.data import y\n"})
    _advance_main(work, {"policies/architecture.apl": POLICY + "allow api -> data\n"})
    code, out, _ = run(capsys)
    assert code == 1
    assert "closed:api" in out and "src/api/x.py -> src/data/y.py" in out


@pytest.mark.atc("ATC-41")
def test_exit_1_on_new_violation(work: Repo, capsys) -> None:
    work.commit({"src/api/x.py": "from src.data import y\n"})
    assert run(capsys)[0] == 1


@pytest.mark.atc("ATC-42")
def test_exit_0_without(work: Repo, capsys) -> None:
    work.commit({"src/api/z.py": "from src.services import s\n"})
    assert run(capsys)[0] == 0


@pytest.mark.atc("ATC-43")
def test_exit_2_on_error(work: Repo, capsys, monkeypatch) -> None:
    work.commit({"src/api/x.py": "from src.data import y\n"})
    monkeypatch.setenv("PATH", "")
    code, out, err = run(capsys)
    assert (code, out) == (2, "")
    assert err.startswith("msentinel: ")


def test_yaml_tag_in_config_is_reported_not_exit_1(work: Repo, capsys) -> None:
    _advance_main(work, {"ms-config.yaml": "policies: !include x.apl\n"})
    work.git("rebase", "-q", "origin/main")
    work.commit({"README.md": "x\n"})
    code, out, _ = run(capsys)
    assert code == 0
    assert "ms-config.yaml:1: C001" in out


def test_dot_slash_policy_path_is_applied(work: Repo, capsys) -> None:
    _advance_main(work, {"ms-config.yaml": "policies: [./policies/architecture.apl]\n"})
    work.git("rebase", "-q", "origin/main")
    work.commit({"src/api/x.py": "from src.data import y\n"})
    code, out, _ = run(capsys)
    assert code == 1
    assert "closed:api" in out
    assert "C003" not in out


def test_non_utf8_config_is_reported(work: Repo, capsys) -> None:
    (work.path / "ms-config.yaml").write_bytes(CONFIG.encode("utf-16"))
    work.git("checkout", "-q", "main")
    work.git("add", "ms-config.yaml")
    work.git("commit", "-q", "-m", "utf16 config")
    work.git("push", "-q", "origin", "main")
    work.git("fetch", "-q", "origin")
    work.git("checkout", "-q", "feature")
    work.git("rebase", "-q", "origin/main")
    work.commit({"README.md": "x\n"})
    _, out, _ = run(capsys)
    assert "ms-config.yaml:1: C001 ms-config.yaml is not valid UTF-8" in out


def test_non_utf8_file_name_does_not_crash(work: Repo, capsys) -> None:
    import os

    os.chdir(work.path)
    with open(b"src/api/caf\xe9.py", "wb") as handle:
        handle.write(b"from src.data import y\n")
    work.git("add", "-A")
    work.git("commit", "-q", "-m", "odd name")
    code, out, err = run(capsys)
    assert code == 1, err
    assert "closed:api" in out


LAYOUT = [
    r"Base: origin/main \(merge base [0-9a-f]{7}\)  Model: baseline, \d+ days? old",
    r"Risk: 0\.\d\d \((Low|Medium|High|Critical)\)",
    r"  \S+ = \S+ +[+-]\d+\.\d\d",
    r"  \S+ = \S+ +[+-]\d+\.\d\d",
    r"  \S+ = \S+ +[+-]\d+\.\d\d",
    r"Change Impact Score: \d\.\d\d",
    r"New violations: 1",
]


@pytest.mark.atc("ATC-38")
def test_analyze_prints_report_layout(work: Repo, capsys) -> None:
    # Plan 03 Task 9 (SRS Figure 2.8.1.2; spec §9): this order, no reviewers line.
    import re

    work.commit({"src/api/x.py": "from src.services import s\nfrom src.data import y\n"})
    code, out, _ = run(capsys)
    lines = out.splitlines()
    for pattern, line in zip(LAYOUT, lines, strict=False):
        assert re.fullmatch(pattern, line), (pattern, line)
    assert re.fullmatch(r"  HIGH +src/api/x\.py:\d+  closed:api", lines[7])
    assert "CDI unavailable: run msentinel retrain" in out
    assert re.search(r"^PR Quality Category: (High|Medium|Low)$", out, re.M)
    assert lines[-1] == "Exit status: 1 (new violations found)"
    assert "reviewer" not in out.lower()
    assert code == 1


@pytest.mark.atc("ATC-39")
def test_analyze_after_retrain_shows_cdi(work: Repo, capsys) -> None:
    import re

    from ms_cli.main import main

    assert main(["retrain", "--base", "origin/main"]) == 0
    capsys.readouterr()
    work.commit({"src/api/x.py": "from src.services import s\nfrom src.data import y\n"})
    code, out, _ = run(capsys)
    assert re.search(r"^CDI delta: [+-]\d+\.\d\d \(Limited Debt Mode, provisional\)$", out, re.M)
    assert code == 1


@pytest.mark.atc("ATC-40")
def test_analyze_stores_report_row(work: Repo, capsys) -> None:
    import sqlite3

    work.commit({"src/api/x.py": "from src.services import s\nfrom src.data import y\n"})
    run(capsys)
    db = sqlite3.connect(work.path / ".git" / "mergesentinel" / "results.db")
    rows = db.execute("SELECT branch, risk_band, quality_category FROM reports").fetchall()
    assert len(rows) == 1 and rows[0][0] == "feature"
    assert db.execute("SELECT rule_id FROM report_violations").fetchall() == [("closed:api",)]


def test_bad_schema_exit2(work: Repo, capsys) -> None:
    import sqlite3

    work.commit({"src/api/x.py": "from src.services import s\n"})
    run(capsys)
    path = work.path / ".git" / "mergesentinel" / "results.db"
    db = sqlite3.connect(path)
    db.execute("UPDATE meta SET value='0' WHERE key='schema_version'")
    db.commit()
    code, out, err = run(capsys)
    assert (code, out) == (2, "")
    assert err == (
        f"msentinel: results database schema 0 is not supported; delete {path.resolve()} "
        "and run msentinel retrain\n"
    )


def test_model_dir_override(work: Repo, capsys, tmp_path) -> None:
    work.commit({"src/api/x.py": "from src.services import s\n"})
    code, _, _ = run(capsys, "--model-dir", str(tmp_path / "elsewhere"))
    assert code == 0
    assert (tmp_path / "elsewhere" / "results.db").exists()
    assert not (work.path / ".git" / "mergesentinel").exists()


def test_retraining_needed_reason_is_not_guessed() -> None:
    """The stored model may be unusable for a schema mismatch or missing files; the line says
    so without claiming which (final review M3; D-241)."""
    from ms_core.domain.risk.scorer import RiskAssessment

    from ms_cli.analyze_cmd import model_line

    risk = RiskAssessment(0.2, "low", (), "m-1", "v2", "baseline", None, True)
    assert model_line(risk, None) == (  # type: ignore[arg-type]
        "Model: baseline (retraining needed: the stored repository model cannot be used; "
        "run msentinel retrain)"
    )
