"""Change Impact Score (Spec 01 §6; D-064): BFS over reversed dependency edges, scaled to 0–1."""

from collections import deque
from dataclasses import dataclass

from ms_core.domain.architecture.builtins import component
from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.ports.git import ChangedFile


@dataclass(frozen=True)
class ChangeImpact:
    score: float
    direct: int
    indirect: int
    modules: int


def _distances(graph: DependencyGraph, starts: set[str]) -> dict[str, int]:
    """Steps from each file to the nearest start, following edges backwards (dependents)."""
    dist = {s: 0 for s in starts}
    queue = deque(starts)
    while queue:
        node = queue.popleft()
        for dependent in graph.dependents(node):
            if dependent not in dist:
                dist[dependent] = dist[node] + 1
                queue.append(dependent)
    return dist


def change_impact(
    base: DependencyGraph, head: DependencyGraph, changed: list[ChangedFile]
) -> ChangeImpact:
    """|D1 ∪ D2| ÷ (file nodes at head − changed files at head); 0 when that is 0.

    Dependents of deleted files come from the base graph (nothing imports them at head).
    Only files that exist at head count as dependents, so the score stays within 0–1.
    """
    alive = {c.path for c in changed if c.status != "D" and c.path in head.files}
    deleted = {c.path for c in changed if c.status == "D" and c.path in base.files}
    changed_set = alive | deleted
    distance: dict[str, int] = {}
    for graph, starts in ((head, alive), (base, deleted)):
        for node, d in _distances(graph, starts).items():
            if node in head.files and node not in changed_set:
                distance[node] = min(d, distance.get(node, d))
    direct = sum(1 for d in distance.values() if d == 1)
    indirect = len(distance) - direct
    denominator = len(head.files) - len(alive)
    score = len(distance) / denominator if denominator > 0 else 0.0
    modules = len({component(p) for p in changed_set | set(distance)})
    return ChangeImpact(score, direct, indirect, modules)
