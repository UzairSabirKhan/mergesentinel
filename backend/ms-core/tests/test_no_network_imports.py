"""Static guard: ms_core never imports a network-capable module (CON-3, D-081)."""

import ast
import importlib
from pathlib import Path

import pytest

BANNED = frozenset(
    {
        "socket",
        "ssl",
        "http",
        "urllib",
        "urllib3",
        "ftplib",
        "smtplib",
        "poplib",
        "imaplib",
        "xmlrpc",
        "socketserver",
        "requests",
        "httpx",
        "aiohttp",
        "websockets",
        "grpc",
    }
)
SRC = Path(__file__).resolve().parents[1] / "src" / "ms_core"


def _top_level_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


@pytest.mark.atc("ATC-49")
def test_core_imports_no_network_modules() -> None:
    files = sorted(SRC.rglob("*.py"))
    assert files, f"no sources found under {SRC}"
    offenders = {
        str(f.relative_to(SRC)): sorted(_top_level_imports(f) & BANNED)
        for f in files
        if _top_level_imports(f) & BANNED
    }
    assert offenders == {}
    assert importlib.import_module("ms_core").__version__ == "0.1.0"
