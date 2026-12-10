"""Codebase Degradation Index in Limited mode (D-050, D-056, D-112, D-113, D-199).

CDI(p) = Σ wᵢ·zᵢ over the component deltas, where zᵢ is the delta standardised with the
repository's reference statistics (the oldest 200 recorded merges), each standard deviation
floored, and each z clipped to ±3. Limited mode has no coverage, so the D-199 weights are
renormalised over the four available components. The weights are provisional until the pooled
fitting run (D-111, D-134), and every CDI says so.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from ms_core.domain.debt.measure import RawDeltas
from ms_core.domain.policy.violation import Violation

COMPONENTS = ("complexity", "coupling", "duplication", "violations")
LIMITED_WEIGHTS: dict[str, float] = {
    "complexity": 0.25,
    "coupling": 0.3125,
    "duplication": 0.1875,
    "violations": 0.25,
}
SD_FLOORS: dict[str, float] = {
    "complexity": 1.0,  # one unit of cyclomatic complexity
    "coupling": 1.0,  # one dependency edge
    "duplication": 0.001,  # 0.1 percentage point of duplicated-line share
    "violations": 1.0,  # one violating edge (D-199)
}
REFERENCE_MERGES = 200
MIN_HISTORY = 30
Z_CLIP = 3.0
_EDGE_RULES = ("deny:", "closed:", "package:")


def is_edge_violation(v: Violation) -> bool:
    """True for violations that are dependency edges (APL deny, transitive deny, closed layer and
    package deny). Built-in cycle/coupling violations and custom-rule findings are not edges."""
    return v.rule_id.startswith(_EDGE_RULES)


@dataclass(frozen=True)
class CdiDeltas:
    complexity: float
    coupling: float
    duplication: float
    violations: float

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


@dataclass(frozen=True)
class CdiParameters:
    means: dict[str, float]
    std_devs: dict[str, float]
    weights: dict[str, float]
    provisional: bool
    reference_merges: int


@dataclass(frozen=True)
class CdiRecord:
    mode: str
    raw: CdiDeltas
    standardised: dict[str, float]
    value: float
    provisional: bool


class CdiCalculator:
    def deltas(self, raw: RawDeltas, new_violations: list[Violation]) -> CdiDeltas:
        """The four Limited-mode components; ΔArchViolations = new violating edges (D-112)."""
        edges = sum(1 for v in new_violations if is_edge_violation(v))
        return CdiDeltas(raw.complexity, raw.coupling, raw.duplication, float(edges))

    def parameters_from(self, history: list[CdiDeltas]) -> CdiParameters:
        """Mean and floored population SD of each component over the oldest 200 merges.

        ``history`` is oldest first; with fewer than 200 merges, all of them are used.
        """
        reference = history[:REFERENCE_MERGES]
        means: dict[str, float] = {}
        std_devs: dict[str, float] = {}
        for name in COMPONENTS:
            values = [getattr(d, name) for d in reference]
            mean = sum(values) / len(values) if values else 0.0
            variance = sum((v - mean) ** 2 for v in values) / len(values) if values else 0.0
            means[name] = mean
            std_devs[name] = max(math.sqrt(variance), SD_FLOORS[name])
        return CdiParameters(means, std_devs, dict(LIMITED_WEIGHTS), True, len(reference))

    def compute(self, deltas: CdiDeltas, p: CdiParameters) -> CdiRecord:
        standardised: dict[str, float] = {}
        for name in COMPONENTS:
            z = (getattr(deltas, name) - p.means[name]) / p.std_devs[name]
            standardised[name] = max(-Z_CLIP, min(Z_CLIP, z))
        value = sum(p.weights[name] * standardised[name] for name in COMPONENTS)
        return CdiRecord("limited", deltas, standardised, value, p.provisional)
