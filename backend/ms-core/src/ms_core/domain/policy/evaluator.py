"""PolicyEvaluator (CD-4b): APL and built-in rules, reporting only new violations (D-063, D-094)."""

from collections import Counter, deque
from collections.abc import Iterable
from datetime import datetime

from ms_core.domain.architecture import builtins
from ms_core.domain.architecture.graph import DependencyGraph, is_package
from ms_core.domain.config import SEVERITIES, Config
from ms_core.domain.debt.cdi import MIN_HISTORY, window_start
from ms_core.domain.policy.ast import DenyRule
from ms_core.domain.policy.layers import assign_layers
from ms_core.domain.policy.policy_set import PolicySet
from ms_core.domain.policy.violation import Violation
from ms_core.ports.results import ErosionState, MergeRecord, ViolationEdge

__all__ = ["PolicyEvaluator", "Violation"]


def _sort_key(v: Violation) -> tuple[int, str, str, str]:
    return (-SEVERITIES.index(v.severity), v.source, v.target, v.rule_id)


class PolicyEvaluator:
    def erosion(
        self,
        edges: list[ViolationEdge],
        merges: list[MergeRecord],
        window: str,
        as_of: datetime,
        config: Config,
    ) -> list[ErosionState]:
        """Erosion per layer pair (SDD CD-4b PolicyEvaluator.erosion); see ``erosion``."""
        return erosion(edges, merges, window, as_of, config)

    def violations(
        self, policy_set: PolicySet, graph: DependencyGraph, config: Config
    ) -> set[Violation]:
        """Every direct, package, closed-layer and built-in violation present in ``graph``."""
        layers, _ = assign_layers(graph.files, policy_set)
        found = set(self._edge_violations(policy_set, graph, layers, config))
        found |= builtins.cycle_violations(graph)
        found |= builtins.coupling_violations(graph, config)
        return found

    def new_violations(
        self,
        policy_set: PolicySet,
        base: DependencyGraph,
        head: DependencyGraph,
        config: Config,
    ) -> list[Violation]:
        """Violations at ``head`` whose identity is absent at ``base``, plus transitive denies."""
        before = {v.identity() for v in self.violations(policy_set, base, config)}
        base_cycles = [set(c) for c in builtins.component_cycles(base)]
        head_cycles = {",".join(c): set(c) for c in builtins.component_cycles(head)}
        new = set()
        for v in self.violations(policy_set, head, config):
            if v.rule_id == "builtin:cycle":
                # New only if its components were not already mutually dependent at base:
                # a cycle that shrank or split is not new; one that grew is.
                if not any(head_cycles[v.target] <= old for old in base_cycles):
                    new.add(v)
            elif v.identity() not in before:
                new.add(v)
        new |= self._transitive(policy_set, base, head, config)
        return sorted(new, key=_sort_key)

    @staticmethod
    def _edge_violations(
        policy_set: PolicySet, graph: DependencyGraph, layers: dict[str, str], config: Config
    ) -> Iterable[Violation]:
        direct = {
            (d.source, d.target): d
            for d in policy_set.denies
            if not d.transitive and not d.target_is_package
        }
        packages = {(d.source, d.target): d for d in policy_set.denies if d.target_is_package}
        closed = policy_set.closed_layers()
        for src, dst in graph.edges:
            src_layer = layers.get(src)
            if src_layer is None:
                continue
            line = graph.line_of(src, dst)
            if is_package(dst):
                name = dst.removeprefix("package:")
                rule = packages.get((src_layer, name))
                if rule is not None:
                    yield Violation(
                        f"package:{src_layer}->{name}",
                        src,
                        dst,
                        rule.severity or config.default_deny_severity,
                        line,
                        f"'{src}' ({src_layer}) imports package '{name}', denied for {src_layer}",
                        f"remove the '{name}' import from layer {src_layer}",
                    )
                continue
            dst_layer = layers.get(dst)
            if dst_layer is None or dst_layer == src_layer:
                continue
            rule = direct.get((src_layer, dst_layer))
            if rule is not None:
                yield Violation(
                    f"deny:{src_layer}->{dst_layer}",
                    src,
                    dst,
                    rule.severity or config.default_deny_severity,
                    line,
                    f"'{src}' ({src_layer}) imports '{dst}' ({dst_layer}); "
                    f"denied by 'deny {src_layer} -> {dst_layer}'",
                    f"remove the import or move the code out of layer {dst_layer}",
                )
            elif src_layer in closed and (src_layer, dst_layer) not in policy_set.allows:
                yield Violation(
                    f"closed:{src_layer}",
                    src,
                    dst,
                    config.closed_layer_severity,
                    line,
                    f"'{src}' ({src_layer}) imports '{dst}' ({dst_layer}); layer {src_layer} "
                    f"is closed and has no 'allow {src_layer} -> {dst_layer}'",
                    f"go through an allowed layer or add 'allow {src_layer} -> {dst_layer}'",
                )

    @staticmethod
    def _transitive(
        policy_set: PolicySet, base: DependencyGraph, head: DependencyGraph, config: Config
    ) -> set[Violation]:
        """``deny a ->> b``: a new edge that creates a new (a-file, b-file) path (D-094)."""
        rules = [d for d in policy_set.denies if d.transitive and not d.target_is_package]
        if not rules:
            return set()
        new_edges = sorted(
            (u, v) for u, v in head.edges - base.edges if not is_package(v) and u != v
        )
        head_layers, _ = assign_layers(head.files, policy_set)
        found: set[Violation] = set()
        base_reach: dict[str, set[str]] = {}
        for rule in rules:
            for u, v in new_edges:
                pair = _new_pair(rule, u, v, head, base, head_layers, base_reach)
                if pair is None:
                    continue
                a_file, b_file = pair
                found.add(
                    Violation(
                        f"deny:{rule.source}->>{rule.target}",
                        u,
                        v,
                        rule.severity or config.default_deny_severity,
                        head.line_of(u, v),
                        f"new import '{u}' -> '{v}' creates a path from '{a_file}' ({rule.source}) "
                        f"to '{b_file}' ({rule.target}); denied by "
                        f"'deny {rule.source} ->> {rule.target}'",
                        f"remove the import or break the path from {rule.source} to {rule.target}",
                    )
                )
        return found


def _bfs(start: str, step: dict[str, set[str]]) -> set[str]:
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in step.get(node, ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def _adjacency(graph: DependencyGraph, reverse: bool = False) -> dict[str, set[str]]:
    adj: dict[str, set[str]] = {}
    for u, v in graph.edges:
        if is_package(v):
            continue
        a, b = (v, u) if reverse else (u, v)
        adj.setdefault(a, set()).add(b)
    return adj


def _new_pair(
    rule: DenyRule,
    u: str,
    v: str,
    head: DependencyGraph,
    base: DependencyGraph,
    head_layers: dict[str, str],
    base_reach: dict[str, set[str]],
) -> tuple[str, str] | None:
    """First (a-file, b-file) pair, in sorted order, reachable through (u, v) only at head."""
    sources = sorted(
        f for f in _bfs(u, _adjacency(head, reverse=True)) if head_layers.get(f) == rule.source
    )
    targets = sorted(f for f in _bfs(v, _adjacency(head)) if head_layers.get(f) == rule.target)
    if not sources or not targets:
        return None
    forward = _adjacency(base)
    for a_file in sources:
        if a_file not in base_reach:
            base_reach[a_file] = _bfs(a_file, forward) if a_file in base.files else set()
        for b_file in targets:
            if b_file not in base_reach[a_file]:
                return a_file, b_file
    return None


def erosion(
    edges: list[ViolationEdge],
    merges: list[MergeRecord],
    window: str,
    as_of: datetime,
    config: Config,
) -> list[ErosionState]:
    """Erosion per layer pair over one window (D-096, D-264, FR13.3; spec §5).

    flow = violating edges introduced − resolved by merges in the window (the velocity);
    stock = edges open at ``as_of``. Pairs need both layers, so package and unlayered edges
    are left out. Not classified (empty) below 30 merges up to ``as_of``.
    """
    upto = sorted((m for m in merges if m.merged_at <= as_of), key=lambda m: m.merged_at)
    lo = window_start([m.merged_at for m in upto], window, as_of)
    if len(upto) < MIN_HISTORY:
        return []
    position = {m.sha: i for i, m in enumerate(upto)}
    flow: Counter[tuple[str, str]] = Counter()
    stock: Counter[tuple[str, str]] = Counter()
    pairs: set[tuple[str, str]] = set()
    for e in edges:
        introduced = position.get(e.introduced)
        if e.source_layer is None or e.target_layer is None or introduced is None:
            continue
        pair = (e.source_layer, e.target_layer)
        pairs.add(pair)
        resolved = position.get(e.resolved) if e.resolved is not None else None
        flow[pair] += (introduced >= lo) - (resolved is not None and resolved >= lo)
        stock[pair] += resolved is None
    states = []
    for pair in sorted(pairs):
        f = flow[pair]
        if f > config.erosion_eroding_above:
            state = "eroding"
        elif f < config.erosion_recovering_below:
            state = "recovering"
        else:
            state = "stable"
        states.append(ErosionState(*pair, window, f, stock[pair], state, upto[-1].sha))
    return states
