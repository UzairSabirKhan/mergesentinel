"""Dataset replay (D-104) and data checks (design §5.6).

Units are replayed oldest first with the incremental dependency graph; each unit that is not a
bot's and touches a supported file becomes one row. ``live_features`` computes the same vector
from scratch for one (base, head) pair; the parity test proves the two paths agree (D-240).
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from ms_core.domain.architecture.analyzer import ArchitectureAnalyzer
from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.debt.measure import RawDeltas, measure_deltas
from ms_core.domain.history.features import HistoryIndex
from ms_core.domain.history.units import IntegrationUnit, integration_units, is_bot
from ms_core.domain.risk.features import FeatureVector, compute_features, is_supported_change
from ms_core.domain.risk.labelling import TrainingCancelled, UnitLabel
from ms_core.ports.git import EMPTY_TREE, ChangedFile, GitRepositoryPort

_EMPTY_GRAPH = DependencyGraph(frozenset(), frozenset())


class DataCheckFailed(Exception):
    """The dataset is unfit for training; the message says why."""


@dataclass(frozen=True)
class Row:
    unit: str
    merged_at: datetime
    features: FeatureVector
    label: int
    confidence: str
    deltas: RawDeltas


@dataclass(frozen=True)
class UnitReplay:
    """One replayed integration unit, handed to the history recorder (D-263, SDD SQ-12)."""

    unit: IntegrationUnit
    base: str
    head: str
    base_graph: DependencyGraph
    head_graph: DependencyGraph
    changed: list[ChangedFile]
    deltas: RawDeltas


@dataclass
class DatasetStats:
    units: int = 0
    rows: int = 0
    bots: int = 0
    no_supported: int = 0
    jscpd_failures: int = 0
    by_kind: dict[str, int] = field(default_factory=dict)


def _committed_at(git: GitRepositoryPort, rev: str) -> datetime:
    return git.first_parent_commits(None, rev)[-1].committed_at


def build_dataset(
    git: GitRepositoryPort,
    units: list[IntegrationUnit],
    labels: dict[str, UnitLabel],
    cancelled: Callable[[], bool],
    on_unit: Callable[[UnitReplay], None] | None = None,
) -> tuple[list[Row], DatasetStats]:
    analyzer = ArchitectureAnalyzer()
    history = HistoryIndex.build(git, units)
    stats = DatasetStats(units=len(units))
    graph = _EMPTY_GRAPH
    if units and units[0].base is not None:
        graph = analyzer.build_graph(git, units[0].base)
    rows: list[Row] = []
    for position, unit in enumerate(units):
        if cancelled():
            raise TrainingCancelled("cancelled during replay")
        stats.by_kind[unit.kind] = stats.by_kind.get(unit.kind, 0) + 1
        base = unit.base or EMPTY_TREE
        changed = git.changed_files(base, unit.sha)
        head_graph = analyzer.update_graph(graph, git, unit.sha, changed)
        base_graph, graph = graph, head_graph
        if is_bot(unit.author_name, unit.author_email):
            stats.bots += 1
            if on_unit is not None:  # every first-parent unit is recorded (D-248)
                analysed = [
                    c for c in changed if is_supported_change(c)
                ]  # as for human merges (D-165)
                deltas = measure_deltas(git, base, unit.sha, analysed, base_graph, head_graph)
                on_unit(UnitReplay(unit, base, unit.sha, base_graph, head_graph, changed, deltas))
            continue
        if position > 0:
            as_of = units[position - 1].merged_at
        elif unit.base is not None:
            as_of = _committed_at(git, unit.base)
        else:
            as_of = unit.merged_at
        features, deltas = compute_features(
            git, base, unit.sha, base_graph, head_graph, changed,
            unit.author_email, history, as_of, upto=position,
        )  # fmt: skip
        if on_unit is not None:
            on_unit(UnitReplay(unit, base, unit.sha, base_graph, head_graph, changed, deltas))
        if features.as_dict()["files_touched"] == 0:
            stats.no_supported += 1
            continue
        stats.jscpd_failures += int(deltas.jscpd_failed)
        label = labels[unit.sha]
        rows.append(Row(unit.sha, unit.merged_at, features, label.label, label.confidence, deltas))
    stats.rows = len(rows)
    return rows, stats


def live_features(
    git: GitRepositoryPort, base: str | None, head: str, author_email: str | None = None
) -> FeatureVector:
    """Features of one (base, head) pair from scratch (the live path, D-117).

    The author defaults to the head commit's author (D-243, live scoring).
    """
    features, _ = live_features_and_deltas(git, base, head, author_email)
    return features


def live_features_and_deltas(
    git: GitRepositoryPort,
    base: str | None,
    head: str,
    author_email: str | None = None,
    *,
    base_graph: DependencyGraph | None = None,
    head_graph: DependencyGraph | None = None,
    changed: list[ChangedFile] | None = None,
) -> tuple[FeatureVector, RawDeltas]:
    """The live path with optional precomputed graphs and changed files, so an analysis that has
    already built them for the policy check does not build them twice (SDD SQ-4)."""
    analyzer = ArchitectureAnalyzer()
    head_info = git.first_parent_commits(None, head)[-1]
    if base is None:
        units: list[IntegrationUnit] = []
        base_rev, as_of = EMPTY_TREE, head_info.committed_at
        base_graph = _EMPTY_GRAPH
    else:
        units = integration_units(git, base)
        base_rev, as_of = base, units[-1].merged_at
        if base_graph is None:
            base_graph = analyzer.build_graph(git, base)
    if head_graph is None:
        head_graph = analyzer.build_graph(git, head)
    if changed is None:
        changed = git.changed_files(base_rev, head)
    return compute_features(
        git, base_rev, head, base_graph, head_graph, changed,
        author_email or head_info.author_email, HistoryIndex.build(git, units), as_of,
    )  # fmt: skip


def check_dataset(train: list[Row], validation: list[Row], test: list[Row]) -> None:
    """Stop before training if the rows are unfit (design §5.6)."""
    seen: set[str] = set()
    for name, rows in (("training", train), ("validation", validation), ("test", test)):
        local: set[str] = set()
        for row in rows:
            if not all(math.isfinite(v) for v in row.features.values):
                raise DataCheckFailed(f"non-finite feature value in unit {row.unit[:12]}")
            if row.unit in local:
                raise DataCheckFailed(f"duplicate unit {row.unit[:12]} in {name}")
            if row.unit in seen:
                raise DataCheckFailed(f"unit {row.unit[:12]} is in more than one split")
            local.add(row.unit)
        seen |= local
    for earlier, later, names in ((train, validation, "training/validation"),
                                  (validation, test, "validation/test")):  # fmt: skip
        if (
            earlier
            and later
            and max(r.merged_at for r in earlier) > min(r.merged_at for r in later)
        ):
            raise DataCheckFailed(f"{names} splits are out of time order")
