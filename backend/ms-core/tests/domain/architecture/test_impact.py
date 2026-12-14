"""Change Impact Score (Spec 01 §6; D-064, FR5.3)."""

import pytest

from ms_core.domain.architecture.analyzer import ArchitectureAnalyzer
from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.architecture.impact import ChangeImpact
from ms_core.ports.git import ChangedFile

ANALYZER = ArchitectureAnalyzer()


def g(files: set[str], edges: set[tuple[str, str]]) -> DependencyGraph:
    return DependencyGraph.from_edges(files, edges)


def modified(*paths: str) -> list[ChangedFile]:
    return [ChangedFile(p, None, 1, 0, "M") for p in paths]


@pytest.mark.atc("ATC-23")
def test_chain_direct_and_indirect() -> None:
    chain = g({"x/a.py", "y/b.py", "z/c.py"}, {("x/a.py", "y/b.py"), ("y/b.py", "z/c.py")})
    impact = ANALYZER.change_impact(chain, chain, modified("z/c.py"))
    assert impact == ChangeImpact(score=1.0, direct=1, indirect=1, modules=3)


def test_isolated_change_scores_zero() -> None:
    graph = g({"a.py", "b.py", "c.py"}, {("a.py", "b.py")})
    assert ANALYZER.change_impact(graph, graph, modified("c.py")) == ChangeImpact(0.0, 0, 0, 1)


def test_all_files_changed_scores_zero() -> None:
    graph = g({"a.py", "b.py"}, {("a.py", "b.py")})
    impact = ANALYZER.change_impact(graph, graph, modified("a.py", "b.py"))
    assert impact.score == 0.0


def test_partial_score() -> None:
    graph = g({"a.py", "b.py", "c.py", "d.py", "e.py"}, {("a.py", "b.py")})
    assert ANALYZER.change_impact(graph, graph, modified("b.py")).score == 0.25


def test_cycle_terminates() -> None:
    graph = g({"a.py", "b.py", "c.py"}, {("a.py", "b.py"), ("b.py", "c.py"), ("c.py", "a.py")})
    impact = ANALYZER.change_impact(graph, graph, modified("a.py"))
    assert (impact.direct, impact.indirect) == (1, 1)


def test_unsupported_changed_files_ignored() -> None:
    graph = g({"a.py", "b.py"}, {("a.py", "b.py")})
    impact = ANALYZER.change_impact(graph, graph, modified("README.md"))
    assert impact == ChangeImpact(0.0, 0, 0, 0)


def test_deleted_file_dependents_from_base_graph() -> None:
    base = g({"a.py", "b.py", "gone.py", "x.py"}, {("a.py", "b.py"), ("b.py", "gone.py")})
    head = g({"a.py", "b.py", "x.py"}, {("a.py", "b.py")})
    deleted = [ChangedFile("gone.py", None, 0, 3, "D")]
    impact = ANALYZER.change_impact(base, head, deleted)
    assert (impact.direct, impact.indirect) == (1, 1)
    assert abs(impact.score - 2 / 3) < 1e-12
