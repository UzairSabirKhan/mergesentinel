"""LocalRuleRunner and custom rules in ``msentinel analyze`` (CON-18, FE-8, FR12.11; D-124,
D-216, D-223, D-236; Spec 01 §7; pre-demo design §2; Review Focus 4)."""

import json
import os
import time
from pathlib import Path

import pytest
from ms_core.domain.policy.custom import CustomRule

from ms_cli.main import main
from ms_cli.rule_runner import LocalRuleRunner
from tests.conftest import CONFIG, Repo


def rule_source(rule_id: str, *body: str, imports: str = "") -> str:
    """A RuleBase rule file whose check() runs ``body`` (one statement per argument)."""
    lines = [*([imports] if imports else []), "from ms_core.rules import RuleBase, finding", "",
             "class Rule(RuleBase):", f'    rule_id = "{rule_id}"', "",
             "    def check(self, graph):", *("        " + b for b in body)]  # fmt: skip
    return "\n".join(lines) + "\n"


# Runner tests call LocalRuleRunner directly, which does not validate, so some of these
# rules import os on purpose. analyze validates first (CON-18).
FILES = rule_source(
    "FILES",
    'print("debug output must not break the result")',
    'return [finding("file", f, "file " + f, file=f) for f in graph["files"]]',
)
HANG = rule_source("HANG", "while True:", "    pass")
GARBAGE = rule_source("GARBAGE", 'os.write(1, b"garbage")', "return []", imports="import os")
BIG = rule_source("BIG", 'return [finding("key", "k", "x" * 2_000_000)]')
BOOM = rule_source("BOOM", 'raise ValueError("boom")')
ENV = rule_source(
    "ENV",
    'return [finding("key", ",".join(sorted(os.environ)), repr(sys.flags.isolated))]',
    imports="import os, sys",
)
ESCAPE = rule_source("ESCAPE", "open('ran.txt', 'w').write('x')", "return []", imports="import os")


def prepare(tmp_path: Path, source: str) -> tuple[CustomRule, Path]:
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "rule.py").write_text(source, encoding="utf-8")
    base = {"files": ["a.py"], "edges": [], "layers": {}}
    head = {"files": ["a.py", "b.py"], "edges": [["b.py", "a.py"]], "layers": {}}
    (folder / "base.json").write_text(json.dumps(base), encoding="utf-8")
    (folder / "head.json").write_text(json.dumps(head), encoding="utf-8")
    return CustomRule("rules/r.py", source, 5), folder


def test_runner_completed(tmp_path: Path) -> None:
    rule, folder = prepare(tmp_path, FILES)
    result = LocalRuleRunner().run(rule, folder, 5)
    assert result.status == "completed", result.error
    assert [f.value for f in result.base] == ["a.py"]
    assert [f.value for f in result.head] == ["a.py", "b.py"]


def test_runner_has_empty_environment_and_isolated_mode(tmp_path: Path) -> None:
    rule, folder = prepare(tmp_path, ENV)
    result = LocalRuleRunner().run(rule, folder, 5)
    assert result.status == "completed", result.error
    assert result.head[0].value in ("", "LC_CTYPE")  # CPython may set LC_CTYPE itself
    assert result.head[0].message == "1"


def test_runner_times_out(tmp_path: Path) -> None:
    rule, folder = prepare(tmp_path, HANG)
    started = time.monotonic()
    result = LocalRuleRunner().run(rule, folder, 1)
    assert time.monotonic() - started < 5
    assert result.status == "timed_out"
    assert result.error == "no result within 1 s"


def test_runner_garbage_output_failed(tmp_path: Path) -> None:
    rule, folder = prepare(tmp_path, GARBAGE)
    result = LocalRuleRunner().run(rule, folder, 5)
    assert (result.status, result.error) == ("failed", "output is not valid JSON")


def test_runner_rule_exception_failed(tmp_path: Path) -> None:
    rule, folder = prepare(tmp_path, BOOM)
    result = LocalRuleRunner().run(rule, folder, 5)
    assert result.status == "failed"
    assert "ValueError: boom" in result.error


def _commit_rules(work: Repo) -> None:
    work.git("checkout", "-q", "main")
    config = CONFIG + (
        "custom_rules:\n  - rules/hang.py\n  - rules/escape.py\n  - rules/big.py\n"
        "  - rules/files.py\nrules:\n  custom_rule_timeout_seconds: 1\n"
    )
    work.commit({"ms-config.yaml": config, "rules/hang.py": HANG, "rules/escape.py": ESCAPE,
                 "rules/big.py": BIG, "rules/files.py": FILES}, "rules")  # fmt: skip
    work.git("push", "-q", "origin", "main")
    work.git("fetch", "-q", "origin")
    work.git("checkout", "-q", "-b", "next")
    work.commit({"src/services/t.py": ""})


def test_analyze_runs_custom_rules_only_when_asked(work: Repo, capsys) -> None:
    """Running a repository's rules is opt-in in the CLI (Uzair, 2026-12-11): without the flag
    each rule is still checked with ast and reported, but nothing runs."""
    _commit_rules(work)
    code = main(["analyze"])
    out = capsys.readouterr().out
    assert code == 0
    assert "  HANG (rules/hang.py): not run (pass --run-custom-rules to run it)" in out
    assert "  FILES (rules/files.py): not run (pass --run-custom-rules to run it)" in out
    assert "rules/escape.py: failed (line 1: import of 'os' is not allowed" in out
    assert not list(Path.cwd().rglob("ran.txt"))
    # a CI job reading only the last line must not mistake skipped rules for a clean pass
    assert out.rstrip().endswith("Exit status: 0 (no new violations; custom rules not run)")


@pytest.mark.atc("ATC-09")
def test_analyze_reports_timed_out_rule_and_continues(work: Repo, capsys) -> None:
    _commit_rules(work)
    code = main(["analyze", "--run-custom-rules"])
    out = capsys.readouterr().out
    assert code == 1
    assert "custom:FILES" in out and "file src/services/t.py" in out
    assert "New violations: 1" in out
    assert "  HANG (rules/hang.py): timed out (no result within 1 s)" in out
    assert "rules/escape.py: failed (line 1: import of 'os' is not allowed" in out
    assert "  BIG (rules/big.py): failed (output larger than 1 MiB)" in out
    assert "  FILES (rules/files.py): completed" in out
    assert not list(Path.cwd().rglob("ran.txt"))  # rejected by the ast check, never run
    assert out.rstrip().endswith("Exit status: 1 (new violations found)")


FLOOD_OUT = rule_source(
    "FLOOD",
    "while True:",
    '    os.write(1, b"x" * 65536)',
    "    time.sleep(0.001)",
    imports="import os, time",
)
FLOOD_ERR = rule_source(
    "CHATTY",
    "while True:",
    '    print("x" * 65535)',
    "    time.sleep(0.001)",
    imports="import time",
)


def test_runner_stops_flooding_stdout_early(tmp_path: Path) -> None:
    rule, folder = prepare(tmp_path, FLOOD_OUT)
    started = time.monotonic()
    result = LocalRuleRunner().run(rule, folder, 3)
    assert time.monotonic() - started < 2  # killed at the cap, not at the time limit
    assert (result.status, result.error) == ("failed", "output larger than 1 MiB")


def test_runner_stops_flooding_stderr_early(tmp_path: Path) -> None:
    rule, folder = prepare(tmp_path, FLOOD_ERR)
    started = time.monotonic()
    result = LocalRuleRunner().run(rule, folder, 3)
    assert time.monotonic() - started < 2
    assert (result.status, result.error) == ("failed", "diagnostic output larger than 1 MiB")


FORKER = rule_source(
    "FORK",
    "pid = os.fork()",
    "if pid == 0:",
    "    while True:",
    "        pass",
    "with open('child.pid', 'w') as f:",
    "    f.write(str(pid))",
    "while True:",
    "    pass",
    imports="import os",
)


def _alive(pid: int) -> bool:
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except FileNotFoundError:
        return False
    return "\nState:\tZ" not in status  # a zombie has already been killed


@pytest.mark.skipif(not hasattr(os, "fork") or not Path("/proc").is_dir(), reason="Linux only")
def test_runner_kills_processes_the_rule_started(tmp_path: Path) -> None:
    """A rule that forks a busy child must not leave it running after the time limit
    (final review M1)."""
    rule, folder = prepare(tmp_path, FORKER)
    result = LocalRuleRunner().run(rule, folder, 1)
    assert result.status == "timed_out"
    pid = int((folder / "child.pid").read_text())
    deadline = time.monotonic() + 3
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    alive = _alive(pid)
    if alive:
        os.kill(pid, 9)  # do not leave it spinning if the test fails
    assert not alive


FORK_AND_RETURN = rule_source(
    "FORKRET",
    "if not os.path.exists('child.pid'):",
    "    pid = os.fork()",
    "    if pid == 0:",
    "        while True:",
    "            pass",
    "    with open('child.pid', 'w') as f:",
    "        f.write(str(pid))",
    "return []",
    imports="import os",
)


@pytest.mark.skipif(not hasattr(os, "fork") or not Path("/proc").is_dir(), reason="Linux only")
def test_runner_returns_when_rule_leaves_a_child_running(tmp_path: Path) -> None:
    """A rule that returns while a child it forked still holds the output pipe must not hang
    the analysis."""
    rule, folder = prepare(tmp_path, FORK_AND_RETURN)
    started = time.monotonic()
    result = LocalRuleRunner().run(rule, folder, 3)
    assert time.monotonic() - started < 3
    assert result.status == "completed", result.error
    pid = int((folder / "child.pid").read_text())
    deadline = time.monotonic() + 3
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    alive = _alive(pid)
    if alive:
        os.kill(pid, 9)
    assert not alive
