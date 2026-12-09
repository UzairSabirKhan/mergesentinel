"""Raw CDI deltas between base and head over the touched supported files (D-105, D-112).

ΔComplexity: summed Lizard cyclomatic complexity, head minus base, on source text read from git.
ΔCoupling: summed fan-out of the touched files, head minus base (Spec 01 §8).
ΔDuplication: jscpd duplicated-line share of the touched files' head snapshot minus base snapshot
(U-11 demo choice). jscpd runs only with local options; it is never given --semantic or a URL.
"""

import json
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath

import lizard

from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.architecture.imports import language_for
from ms_core.ports.git import ChangedFile, GitRepositoryPort

JSCPD_TIMEOUT_S = 60.0


@dataclass(frozen=True)
class RawDeltas:
    complexity: float
    coupling: float
    duplication: float
    jscpd_failed: bool


@lru_cache(maxsize=65536)
def _ccn(suffix: str, source: bytes) -> int:
    """Lizard picks its reader from the file name, so the suffix is part of the cache key."""
    try:
        text = source.decode("utf-8")
    except UnicodeDecodeError:
        return 0
    return int(lizard.analyze_file.analyze_source_code(f"file{suffix}", text).CCN)


def file_complexity(path: str, source: bytes) -> int:
    """Lizard CCN of one supported file; 0 for unsupported or undecodable files.

    Cached by content: during replay the head of one change is the base of the next change to
    the same file, and Lizard's tokenizer dominated replay time (measured 2026-12-09).
    """
    if language_for(path) is None:
        return 0
    return _ccn(PurePosixPath(path).suffix, source)


def complexity_cache_clear() -> None:
    _ccn.cache_clear()


def complexity_cache_hits() -> int:
    return _ccn.cache_info().hits


def jscpd_binary() -> Path | None:
    name = "jscpd.exe" if sys.platform == "win32" else "jscpd"
    candidate = Path(sysconfig.get_path("scripts")) / name
    if candidate.exists():
        return candidate
    found = shutil.which("jscpd")
    return Path(found) if found else None


def duplication_share(files: dict[str, bytes], timeout_s: float = JSCPD_TIMEOUT_S) -> float | None:
    """Duplicated-line share (0–1) of ``files`` by jscpd; ``None`` if jscpd fails."""
    if not files:
        return 0.0
    binary = jscpd_binary()
    if binary is None or not binary.exists():
        return None
    with tempfile.TemporaryDirectory(prefix="ms-jscpd-") as tmp:
        root = Path(tmp) / "src"
        out = Path(tmp) / "report"
        command = [str(binary), "--reporters", "json", "--output", str(out), "--silent",
                   "--no-tips", str(root)]  # fmt: skip
        try:
            for rel, data in files.items():
                target = root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            # cwd=tmp: jscpd reads .jscpd.json and package.json from its working directory, so
            # the analysed repository must not be it (final review C1).
            subprocess.run(command, capture_output=True, timeout=timeout_s, check=True, cwd=tmp)
            report = json.loads((out / "jscpd-report.json").read_text(encoding="utf-8"))
            return float(report["statistics"]["total"]["percentage"]) / 100.0
        except OSError, subprocess.SubprocessError, ValueError, KeyError:
            return None


def measure_deltas(
    git: GitRepositoryPort,
    base: str,
    head: str,
    changed: list[ChangedFile],
    base_graph: DependencyGraph,
    head_graph: DependencyGraph,
) -> RawDeltas:
    base_paths = sorted(
        {c.old_path or c.path for c in changed if c.status != "A"} & {p for p in base_graph.files}
    )
    head_paths = sorted({c.path for c in changed if c.status != "D"} & set(head_graph.files))
    base_files = git.read_files(base, base_paths)
    head_files = git.read_files(head, head_paths)
    complexity = sum(file_complexity(p, d) for p, d in head_files.items()) - sum(
        file_complexity(p, d) for p, d in base_files.items()
    )
    coupling = sum(head_graph.fan_out(p) for p in head_paths) - sum(
        base_graph.fan_out(p) for p in base_paths
    )
    head_share = duplication_share(head_files)
    base_share = duplication_share(base_files)
    failed = head_share is None or base_share is None
    duplication = 0.0 if failed else (head_share or 0.0) - (base_share or 0.0)
    return RawDeltas(float(complexity), float(coupling), duplication, failed)
