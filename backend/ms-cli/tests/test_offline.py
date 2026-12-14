"""Offline guarantees for the CLI (REL-7, FR16.9, CON-3, D-080, D-081)."""

import ast
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import Repo

BANNED = frozenset(
    {
        "socket", "ssl", "http", "urllib", "urllib3", "ftplib", "smtplib", "poplib",
        "imaplib", "xmlrpc", "socketserver", "requests", "httpx", "aiohttp",
        "websockets", "grpc",
    }
)  # fmt: skip
CLI_SRC = Path(__file__).resolve().parents[1] / "src" / "ms_cli"

# Installs an audit hook that ends the process with code 99 on any socket event, then runs the
# CLI. A hook that raised would be catchable by the code under test; os._exit is not.
HARNESS = """
import os, sys
def hook(event, args):
    if event.startswith("socket."):
        sys.stderr.write(f"NETWORK EVENT: {event}\\n")
        sys.stderr.flush()
        os._exit(99)
sys.addaudithook(hook)
if sys.argv[1] == "--probe-socket":
    import socket
    socket.socket()
from ms_cli.main import main
sys.exit(main(sys.argv[1:]))
"""


def run_guarded(cwd: Path, *argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", HARNESS, *argv], cwd=cwd, capture_output=True, text=True
    )


def test_cli_imports_no_network_modules() -> None:
    offenders = {}
    for path in sorted(CLI_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
        if names & BANNED:
            offenders[path.name] = sorted(names & BANNED)
    assert offenders == {}


def test_audit_hook_detects_a_socket(tmp_path: Path) -> None:
    """Negative control: the harness really catches socket use."""
    proc = run_guarded(tmp_path, "--probe-socket")
    assert proc.returncode == 99
    assert "NETWORK EVENT: socket." in proc.stderr


def test_commands_open_no_socket(work: Repo) -> None:
    retrain = run_guarded(work.path, "retrain", "--base", "origin/main")
    assert retrain.returncode == 0, retrain.stderr
    assert "NETWORK EVENT" not in retrain.stderr
    work.commit({"src/api/x.py": "from src.data import y\nimport requests\n"})
    analyze = run_guarded(work.path, "analyze")
    assert analyze.returncode in (0, 1), analyze.stderr
    assert "NETWORK EVENT" not in analyze.stderr
    assert "closed:api" in analyze.stdout
    check = run_guarded(work.path, "policy", "check", "policies/architecture.apl")
    assert (check.returncode, check.stdout) == (0, "valid\n")
    assert "NETWORK EVENT" not in check.stderr


def _network_namespace_available() -> bool:
    if shutil.which("unshare") is None:
        return False
    return subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode == 0


@pytest.mark.skipif(
    not _network_namespace_available(), reason="unprivileged network namespaces unavailable"
)
@pytest.mark.atc("ATC-48")
def test_analyze_runs_in_network_namespace(work: Repo) -> None:
    retrain = subprocess.run(
        ["unshare", "-rn", sys.executable, "-m", "ms_cli.main", "retrain", "--base", "origin/main"],
        cwd=work.path,
        capture_output=True,
        text=True,
    )
    assert retrain.returncode == 0, retrain.stderr
    work.commit({"src/api/x.py": "from src.data import y\n"})
    proc = subprocess.run(
        ["unshare", "-rn", sys.executable, "-m", "ms_cli.main", "analyze"],
        cwd=work.path,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1, proc.stderr
    assert "closed:api" in proc.stdout
