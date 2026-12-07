"""Built-in rules (D-122): new component cycles and newly excessive coupling."""

import posixpath

from ms_core.domain.architecture.graph import DependencyGraph, is_package
from ms_core.domain.config import Config
from ms_core.domain.policy.violation import Violation

BARREL_NAMES = frozenset({"__init__.py", "index.js", "index.jsx", "index.ts", "index.tsx"})


def component(path: str) -> str:
    """A component is the directory containing the file (Spec 01 §6); the root is '.'."""
    return posixpath.dirname(path) or "."


def _component_edges(graph: DependencyGraph) -> dict[str, set[str]]:
    """Component graph without barrel-file sources (they re-export subpackages)."""
    adj: dict[str, set[str]] = {}
    for src, dst in graph.edges:
        if is_package(dst) or posixpath.basename(src) in BARREL_NAMES:
            continue
        a, b = component(src), component(dst)
        if a != b:
            adj.setdefault(a, set()).add(b)
    return adj


def _strongly_connected(adj: dict[str, set[str]]) -> list[list[str]]:
    """Tarjan's algorithm, iterative (no recursion limit on large repositories)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    result: list[list[str]] = []
    counter = 0
    nodes = sorted(set(adj) | {n for targets in adj.values() for n in targets})
    for root in nodes:
        if root in index:
            continue
        work = [(root, iter(sorted(adj.get(root, ()))))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        while work:
            node, children = work[-1]
            advanced = False
            for child in children:
                if child not in index:
                    index[child] = low[child] = counter
                    counter += 1
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, iter(sorted(adj.get(child, ())))))
                    advanced = True
                    break
                if child in on_stack:
                    low[node] = min(low[node], index[child])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                members = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    members.append(member)
                    if member == node:
                        break
                if len(members) > 1:
                    result.append(sorted(members))
    return result


def component_cycles(graph: DependencyGraph) -> list[list[str]]:
    """Strongly connected sets of two or more components, each sorted."""
    return _strongly_connected(_component_edges(graph))


def cycle_violations(graph: DependencyGraph) -> set[Violation]:
    found = set()
    for members in component_cycles(graph):
        listed = ",".join(members)
        found.add(
            Violation(
                "builtin:cycle",
                members[0],
                listed,
                "high",
                None,
                f"dependency cycle between components {', '.join(members)}",
                "break the cycle by moving shared code to a lower component",
            )
        )
    return found


def coupling_violations(graph: DependencyGraph, config: Config) -> set[Violation]:
    found = set()
    for path in graph.files:
        for kind, value, limit in (
            ("fan_in", graph.fan_in(path), config.max_fan_in),
            ("fan_out", graph.fan_out(path), config.max_fan_out),
        ):
            if value > limit:
                found.add(
                    Violation(
                        "builtin:coupling",
                        path,
                        kind,
                        "medium",
                        None,
                        f"'{path}' has {kind.replace('_', '-')} {value}, "
                        f"above the limit of {limit}",
                        "split the file or reduce its dependencies",
                    )
                )
    return found
