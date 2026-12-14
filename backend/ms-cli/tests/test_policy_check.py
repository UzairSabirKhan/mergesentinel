"""``msentinel policy check`` (FR16.6, D-184, D-246)."""

from pathlib import Path

import pytest

from ms_cli.main import main

M8 = """\
# policies/architecture.apl

layer api     = "src/api/**"
layer service = "src/services/**"
layer data    = "src/data/**"
layer edge    = "src/edge/**"

allow api -> service
allow service -> data

deny edge -> data severity critical
allow edge -> data
deny cache -> data
deny edge -> package "pg" severity urgent
"""
VALID = 'layer api = "src/api/**"\nlayer data = "src/data/**"\ndeny api -> data\n'


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_policy_check_valid_exit_0(repo, capsys) -> None:
    repo.write({"policies/architecture.apl": VALID})
    code, out, _ = run(capsys, "policy", "check", "policies/architecture.apl")
    assert (code, out) == (0, "valid\n")


@pytest.mark.atc("ATC-44")
def test_policy_check_m8_reports_E001_E002_E003_exit_1(repo, capsys) -> None:
    repo.write({"policies/architecture.apl": M8})
    code, out, _ = run(capsys, "policy", "check", "policies/architecture.apl")
    assert code == 1
    assert out.splitlines() == [
        "policies/architecture.apl:12: E002 conflicting rules — allow and deny both declared "
        "for edge -> data (see line 11)",
        "policies/architecture.apl:13: E003 undeclared layer 'cache'",
        "policies/architecture.apl:14: E001 invalid severity 'urgent' — expected low, medium, "
        "high or critical",
        "3 error(s)",
    ]


@pytest.mark.atc("ATC-45")
def test_policy_check_unreadable_exit_2(repo, capsys) -> None:
    code, out, err = run(capsys, "policy", "check", "policies/missing.apl")
    assert code == 2
    assert out == ""
    assert "cannot read" in err


def test_policy_check_non_utf8_exit_2(repo, capsys) -> None:
    (repo.path / "p.apl").write_bytes(b'layer a = "\xff"\n')
    code, _, err = run(capsys, "policy", "check", "p.apl")
    assert code == 2
    assert "cannot read" in err


def test_policy_set_from_config_reports_E004(repo, capsys) -> None:
    repo.write(
        {
            "ms-config.yaml": "policies:\n  - policies/base.apl\n  - policies/architecture.apl\n",
            "policies/base.apl": 'layer api = "lib/api/**"\n',
            "policies/architecture.apl": VALID,
        }
    )
    code, out, _ = run(capsys, "policy", "check", "policies/architecture.apl")
    assert code == 1
    assert out.splitlines()[0].startswith("policies/architecture.apl:1: E004 duplicate layer 'api'")


def test_policy_check_from_subdirectory_resolves_repo_paths(repo, capsys, monkeypatch) -> None:
    repo.write(
        {
            "ms-config.yaml": "policies: [policies/base.apl, policies/architecture.apl]\n",
            "policies/base.apl": 'layer api = "lib/api/**"\n',
            "policies/architecture.apl": VALID,
        }
    )
    monkeypatch.chdir(repo.path / "policies")
    code, out, _ = run(capsys, "policy", "check", "architecture.apl")
    assert code == 1
    assert "E004" in out


def test_policy_check_outside_a_repository(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.apl").write_text(VALID, encoding="utf-8")
    assert run(capsys, "policy", "check", "a.apl")[:2] == (0, "valid\n")


def test_version_and_help(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "msentinel 0.1.0" in capsys.readouterr().out


def test_usage_error_exit_2(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["policy"])
    assert exc.value.code == 2


def test_policy_check_dot_slash_config_path(repo, capsys) -> None:
    repo.write(
        {
            "ms-config.yaml": "policies: [./policies/architecture.apl]\n",
            "policies/architecture.apl": VALID,
        }
    )
    assert run(capsys, "policy", "check", "policies/architecture.apl")[:2] == (0, "valid\n")
