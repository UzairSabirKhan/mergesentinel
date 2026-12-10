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
from datetime import datetime, timedelta

import numpy as np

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
WINDOWS = ("7d", "30d", "90d", "last50")
_WINDOW_DAYS = {"7d": 7, "30d": 30, "90d": 90}
LAST_N = 50
SCALED_MAD = 1.4826  # MAD → SD under normality (Leys et al. 2013)
SUDDEN_K = 2.5  # Leys et al. 2013, "moderately conservative"
GRADUAL_K = 2.0  # band of past window means, in scaled MADs (Uzair, final review; was 1)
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

    @property
    def measured_change(self) -> bool:
        """False when all four deltas are zero (docs, CI or files outside the analysed
        languages). Such merges are recorded but kept out of the robust statistics: they share
        one CDI and would collapse the MAD to 0 (Uzair, final review C1/I1)."""
        return any((self.complexity, self.coupling, self.duplication, self.violations))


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


def _median_mad(values: np.ndarray) -> tuple[float, float]:
    """Median and scaled MAD of ``values``."""
    median = float(np.median(values))
    return median, SCALED_MAD * float(np.median(np.abs(values - median)))


def _window_starts(times: list[datetime], window: str) -> list[int]:
    """For each merge position i, the first position inside the window ending at merge i:
    the last 50 merges, or the merges in (t_i - d, t_i]. Two pointers, O(n)."""
    if window == "last50":
        return [max(0, i - LAST_N + 1) for i in range(len(times))]
    if window not in _WINDOW_DAYS:
        raise ValueError(f"unknown window {window!r}; expected one of {', '.join(WINDOWS)}")
    span = timedelta(days=_WINDOW_DAYS[window])
    starts, lo = [], 0
    for t in times:
        while times[lo] <= t - span:
            lo += 1
        starts.append(lo)
    return starts


def window_start(times: list[datetime], window: str, as_of: datetime) -> int:
    """Index of the first merge (``times`` oldest first, all ≤ ``as_of``) in the window ending at
    ``as_of``: the last 50 merges, or those in (as_of − d, as_of]. ``len(times)`` if empty."""
    if window == "last50":
        return max(0, len(times) - LAST_N)
    if window not in _WINDOW_DAYS:
        raise ValueError(f"unknown window {window!r}; expected one of {', '.join(WINDOWS)}")
    cutoff = as_of - timedelta(days=_WINDOW_DAYS[window])
    return next((i for i, t in enumerate(times) if t > cutoff), len(times))


def _classify(
    merge_cdi: float | None, window_mean: float, cdis: np.ndarray, past_means: np.ndarray
) -> str:
    """``merge_cdi`` is the CDI of the merge at as_of (None between merges). Only that merge
    can be sudden (Uzair, final review: per merge, not any merge in the window, which on
    heavy-tailed histories flagged a month after every large merge)."""
    median, mad = _median_mad(cdis)
    if merge_cdi is not None and merge_cdi > median + SUDDEN_K * mad:
        return "sudden_degradation_event"
    if past_means.size == 0:
        return "stable"
    centre, spread = _median_mad(past_means)
    if window_mean > centre + GRADUAL_K * spread:
        return "gradually_degrading"
    if window_mean < centre - GRADUAL_K * spread:
        return "improving"
    return "stable"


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

    def degradation_state(
        self, history: list[tuple[datetime, float]], window: str, as_of: datetime
    ) -> str | None:
        """The window's state as of ``as_of`` (spec §5; D-053, D-114, FR13.4).

        ``history`` is (merged_at, CDI) oldest first. None below 30 merges up to ``as_of``; an
        empty window is stable; the merge at ``as_of`` is a Sudden Degradation Event when its own
        CDI is above median + 2.5 scaled MAD of every CDI up to ``as_of``; otherwise the window
        mean is compared with the median and scaled MAD of the same window's mean at every
        earlier merge position.
        """
        upto = [(t, v) for t, v in history if t <= as_of]
        times = [t for t, _ in upto]
        lo = window_start(times, window, as_of)  # validates the window name
        if len(upto) < MIN_HISTORY:
            return None
        values = np.array([v for _, v in upto], dtype=float)
        means = self._window_means(times, values, window)
        if lo == len(times):
            return "stable"
        at_merge = times[-1] == as_of
        earlier = len(times) - 1 if at_merge else len(times)
        merge_cdi = float(values[-1]) if at_merge else None
        return _classify(merge_cdi, float(values[lo:].mean()), values, means[:earlier])

    def degradation_states(
        self, history: list[tuple[datetime, float]], window: str
    ) -> list[str | None]:
        """``degradation_state`` as of each merge in ``history`` (oldest first), in one pass over
        prefix sums for the window means."""
        if not history:
            if window not in WINDOWS:
                raise ValueError(f"unknown window {window!r}; expected one of {', '.join(WINDOWS)}")
            return []
        times = [t for t, _ in history]
        values = np.array([v for _, v in history], dtype=float)
        means = self._window_means(times, values, window)
        states: list[str | None] = []
        for i in range(len(history)):
            if i + 1 < MIN_HISTORY:
                states.append(None)
                continue
            current = float(values[i])
            states.append(_classify(current, float(means[i]), values[: i + 1], means[:i]))
        return states

    @staticmethod
    def _window_means(times: list[datetime], values: np.ndarray, window: str) -> np.ndarray:
        prefix = np.concatenate(([0.0], np.cumsum(values)))
        starts = np.array(_window_starts(times, window))
        ends = np.arange(1, len(values) + 1)
        return (prefix[ends] - prefix[starts]) / (ends - starts)
