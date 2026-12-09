"""Per-repository datasets for the baseline build and the evaluation, cached on disk.

Each repository is mined once at its pinned snapshot with the ms-core pipeline (units, labels,
replay); the rows are cached as JSON outside the repository so the baseline build, the
leave-one-repository-out runs and the sensitivity runs reuse them.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.debt.measure import RawDeltas
from ms_core.domain.history.units import integration_units
from ms_core.domain.risk.dataset import Row, build_dataset
from ms_core.domain.risk.features import FEATURE_SCHEMA_VERSION, FeatureVector
from ms_core.domain.risk.labelling import ChangeLabeller
from ms_core.domain.risk.manifest import repository_section

from evaluation.common import DATA, clone_for_training

CACHE = DATA / "cache"
_CORE = Path(__file__).resolve().parents[1] / "backend" / "ms-core" / "src" / "ms_core"
# Every source whose change can change a mined row; their digest is part of the cache key.
MINING_SOURCES = tuple(
    _CORE / rel
    for rel in (
        "adapters/git_cli.py", "domain/sources.py", "domain/debt/measure.py",
        "domain/history/units.py", "domain/history/features.py", "domain/risk/diff.py",
        "domain/risk/labelling.py", "domain/risk/features.py", "domain/risk/dataset.py",
        "domain/architecture/analyzer.py", "domain/architecture/graph.py",
        "domain/architecture/imports.py", "domain/architecture/resolve.py",
        "domain/architecture/impact.py", "domain/architecture/builtins.py",
    )
)  # fmt: skip


def sources_digest(paths: tuple[Path, ...] | list[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


# Pinned on the first build (2026-12-09); never changed afterwards (design §5.9, REL-5).
BASELINE_REPOS: dict[str, tuple[str, str, str]] = {
    "flask": ("https://github.com/pallets/flask", "main",
              "49943b5a94413a530761350f04e896f76e8d620e"),
    "requests": ("https://github.com/psf/requests", "main",
                 "76dfda3dbbe33933fa68700320ad889a3b97aa6a"),
    "express": ("https://github.com/expressjs/express", "master",
                "43fca52d28a422c8be48fd489cbd4f2d6152bab6"),
    "axios": ("https://github.com/axios/axios", "v1.x",
              "26fd9fd43a0c8690341a4254abcd60649c27e9c2"),
}  # fmt: skip


@dataclass(frozen=True)
class RepoData:
    name: str
    snapshot: datetime
    rows: list[Row]
    section: dict


def _row_to_json(row: Row) -> dict:
    return {
        "unit": row.unit,
        "merged_at": row.merged_at.isoformat(),
        "features": list(row.features.values),
        "label": row.label,
        "confidence": row.confidence,
        "deltas": [row.deltas.complexity, row.deltas.coupling, row.deltas.duplication,
                   row.deltas.jscpd_failed],
    }  # fmt: skip


def _row_from_json(data: dict) -> Row:
    c, k, d, failed = data["deltas"]
    return Row(data["unit"], datetime.fromisoformat(data["merged_at"]),
               FeatureVector(tuple(data["features"])), data["label"], data["confidence"],
               RawDeltas(c, k, d, failed))  # fmt: skip


def cache_path(name: str, window: int) -> Path:
    sha = BASELINE_REPOS[name][2]
    code = sources_digest(MINING_SOURCES)[:8]
    return CACHE / f"{name}-{sha[:12]}-W{window}-{FEATURE_SCHEMA_VERSION}-{code}.json"


def repository_dataset(name: str, window: int = 365) -> RepoData:
    path = cache_path(name, window)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        return RepoData(name, datetime.fromisoformat(data["snapshot"]),
                        [_row_from_json(r) for r in data["rows"]], data["section"])  # fmt: skip
    url, branch, sha = BASELINE_REPOS[name]
    git = GitCliAdapter(clone_for_training(url, DATA / f"{name}.git", branch))
    units = integration_units(git, sha)
    labels, stats = ChangeLabeller().label(git, units, window, lambda: False)
    rows, dstats = build_dataset(git, units, labels, lambda: False)
    section = repository_section(url, units, labels, rows, stats.unmapped_lines,
                                stats.blamed_lines, dstats.jscpd_failures)  # fmt: skip
    snapshot = units[-1].merged_at
    CACHE.mkdir(parents=True, exist_ok=True)
    payload = {"snapshot": snapshot.isoformat(), "section": section,
               "rows": [_row_to_json(r) for r in rows]}  # fmt: skip
    path.write_text(json.dumps(payload), encoding="utf-8")
    return RepoData(name, snapshot, rows, section)


if __name__ == "__main__":
    import sys
    import time

    args = sys.argv[1:]
    window = 365
    if args[:1] == ["--window"]:
        window, args = int(args[1]), args[2:]
    for repo in args:
        start = time.perf_counter()
        data = repository_dataset(repo, window)
        positives = sum(r.label for r in data.rows)
        seconds = time.perf_counter() - start
        print(f"{repo}: {len(data.rows)} rows, {positives} positives, {seconds:.0f} s", flush=True)
