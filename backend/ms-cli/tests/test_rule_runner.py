"""LocalRuleRunner and custom rules in ``msentinel analyze`` (Plan 03 Task 10; FR12.11; D-124,
D-216, D-223; spec §6.5; Review Focus 4)."""

import json
import os
import time
from pathlib import Path

import pytest
from ms_core.domain.policy.custom import CustomRule

from ms_cli.main import main
from ms_cli.rule_runner import LocalRuleRunner
from tests.conftest import CONFIG, Repo

FILES = (
    'RULE_ID = "FILES"\n\n'
    "def check(graph):\n"
    '    print("debug output must not break the result")\n'
    '    return [{"subject": {"kind": "file", "value": f}, "message": "file " + f,\n'
    '             "file": f, "line": None} for f in graph["files"]]\n'
)
HANG = 'RULE_ID = "HANG"\n\ndef check(graph):\n    while True:\n        pass\n'
GARBAGE = (
    'RULE_ID = "GARBAGE"\nimport os\n\n'
    'def check(graph):\n    os.write(1, b"garbage")\n    return []\n'
)
BIG = (
    'RULE_ID = "BIG"\n\ndef check(graph):\n'
    '    return [{"subject": {"kind": "key", "value": "k"}, "message": "x" * 2_000_000,\n'
    '             "file": None, "line": None}]\n'
)
BOOM = 'RULE_ID = "BOOM"\n\ndef check(graph):\n    raise ValueError("boom")\n'
ENV = (
    'RULE_ID = "ENV"\nimport os, sys\n\ndef check(graph):\n'
    '    return [{"subject": {"kind": "key", "value": ",".join(sorted(os.environ))},\n'
    '             "message": repr(sys.flags.isolated), "file": None, "line": None}]\n'
)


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


def test_analyze_reports_timed_out_rule_and_continues(work: Repo, capsys) -> None:
    work.git("checkout", "-q", "main")
    config = CONFIG + (
        "custom_rules:\n  - rules/hang.py\n  - rules/garbage.py\n  - rules/big.py\n"
        "  - rules/files.py\nrules:\n  custom_rule_timeout_seconds: 1\n"
    )
    work.commit({"ms-config.yaml": config, "rules/hang.py": HANG, "rules/garbage.py": GARBAGE,
                 "rules/big.py": BIG, "rules/files.py": FILES}, "rules")  # fmt: skip
    work.git("push", "-q", "origin", "main")
    work.git("fetch", "-q", "origin")
    work.git("checkout", "-q", "-b", "next")
    work.commit({"src/services/t.py": ""})
    code = main(["analyze"])
    out = capsys.readouterr().out
    assert code == 1
    assert "custom:FILES" in out and "file src/services/t.py" in out
    assert "New violations: 1" in out
    assert "  HANG (rules/hang.py): timed out (no result within 1 s)" in out
    assert "  GARBAGE (rules/garbage.py): failed (output is not valid JSON)" in out
    assert "  BIG (rules/big.py): failed (output larger than 1 MiB)" in out
    assert "  FILES (rules/files.py): completed" in out
    assert out.rstrip().endswith("Exit status: 1 (new violations found)")


FLOOD_OUT = (
    'RULE_ID = "FLOOD"\nimport os, time\n\ndef check(graph):\n'
    "    while True:\n        os.write(1, b'x' * 65536)\n        time.sleep(0.001)\n"
)
FLOOD_ERR = (
    'RULE_ID = "CHATTY"\nimport time\n\ndef check(graph):\n'
    "    while True:\n        print('x' * 65535)\n        time.sleep(0.001)\n"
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


FORKER = (
    'RULE_ID = "FORK"\nimport os\n\ndef check(graph):\n'
    "    pid = os.fork()\n"
    "    if pid == 0:\n        while True:\n            pass\n"
    "    with open('child.pid', 'w') as f:\n        f.write(str(pid))\n"
    "    while True:\n        pass\n"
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


FORK_AND_RETURN = (
    'RULE_ID = "FORKRET"\nimport os\n\ndef check(graph):\n'
    "    if not os.path.exists('child.pid'):\n"
    "        pid = os.fork()\n"
    "        if pid == 0:\n            while True:\n                pass\n"
    "        with open('child.pid', 'w') as f:\n            f.write(str(pid))\n"
    "    return []\n"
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
