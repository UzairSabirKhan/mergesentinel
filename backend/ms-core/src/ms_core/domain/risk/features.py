"""Risk features, schema v1 (Spec 01 §9.1). One function serves training replay and live
scoring (D-240), so the two can never compute a feature differently."""

import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath

from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.architecture.impact import change_impact
from ms_core.domain.debt.measure import RawDeltas, measure_deltas
from ms_core.domain.history.features import HistoryIndex
from ms_core.domain.sources import is_analysed
from ms_core.ports.git import ChangedFile, GitRepositoryPort

FEATURE_SCHEMA_VERSION = "v2"
FEATURE_NAMES: tuple[str, ...] = (
    "lines_added",
    "lines_deleted",
    "files_touched",
    "delta_complexity",
    "delta_coupling",
    "delta_duplication",
    "change_impact",
    "new_edges",
    "author_prior_changes",
    "author_recent_changes",
    "file_prior_changes",
    "file_distinct_authors",
    "file_age_days",
    # v2: Kamei et al. (2013) diffusion dimension (NS, ND, Entropy; NF is files_touched).
    "subsystems_touched",
    "directories_touched",
    "change_entropy",
)
V1_FEATURE_NAMES: tuple[str, ...] = FEATURE_NAMES[:13]


@dataclass(frozen=True)
class FeatureVector:
    values: tuple[float, ...]

    def as_dict(self) -> dict[str, float]:
        return dict(zip(FEATURE_NAMES, self.values, strict=True))


def is_supported_change(change: ChangedFile) -> bool:
    """A change to an analysed file (risk and debt; D-165): by its new or its old path."""
    return bool(is_analysed(change.path) or (change.old_path and is_analysed(change.old_path)))


def compute_features(
    git: GitRepositoryPort,
    base: str,
    head: str,
    base_graph: DependencyGraph,
    head_graph: DependencyGraph,
    changed: list[ChangedFile],
    author_email: str,
    history: HistoryIndex,
    as_of: datetime,
    upto: int | None = None,
) -> tuple[FeatureVector, RawDeltas]:
    supported = [c for c in changed if is_supported_change(c)]
    deltas = measure_deltas(git, base, head, supported, base_graph, head_graph)
    touched = {c.path for c in supported if c.status != "D"}
    new_edges = sum(1 for src, _ in head_graph.edges - base_graph.edges if src in touched)
    history_values = history.features(
        author_email,
        # One history key per file: the old name of a renamed file, where its history lives.
        sorted({c.old_path or c.path for c in supported}),
        as_of,
        upto,
    )
    values = {
        "lines_added": float(sum(c.added for c in supported)),
        "lines_deleted": float(sum(c.deleted for c in supported)),
        "files_touched": float(len(supported)),
        "delta_complexity": deltas.complexity,
        "delta_coupling": deltas.coupling,
        "delta_duplication": deltas.duplication,
        "change_impact": change_impact(base_graph, head_graph, supported).score,
        "new_edges": float(new_edges),
        **history_values,
        **diffusion(supported),
    }
    return FeatureVector(tuple(values[name] for name in FEATURE_NAMES)), deltas


def diffusion(files: list[ChangedFile]) -> dict[str, float]:
    """How widely a change spreads (schema v2): distinct top-level folders, distinct folders, and
    the raw base-2 entropy of changed lines across files. ``path`` is the head path, or the old
    path of a deleted file. A file at the repository root sits in subsystem and directory ".".
    """
    subsystems = {f.path.split("/", 1)[0] if "/" in f.path else "." for f in files}
    directories = {str(PurePosixPath(f.path).parent) for f in files}
    sizes = [f.added + f.deleted for f in files if f.added + f.deleted > 0]
    total = sum(sizes)
    entropy = -sum((n / total) * math.log2(n / total) for n in sizes) if len(sizes) > 1 else 0.0
    return {
        "subsystems_touched": float(len(subsystems)),
        "directories_touched": float(len(directories)),
        "change_entropy": float(entropy),
    }
