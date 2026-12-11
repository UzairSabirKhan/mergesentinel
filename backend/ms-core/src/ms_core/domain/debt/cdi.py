"""Codebase Degradation Index in Limited mode (D-050, D-056, D-112, D-113, D-199).

CDI(p) = Σ wᵢ·zᵢ over the component deltas, where zᵢ is the delta standardised with the
repository's reference statistics (the oldest 200 recorded merges), each standard deviation
floored, and each z clipped to ±3. Limited mode has no coverage, so the D-199 weights are
renormalised over the four available components. The weights are provisional until the pooled
fitting run (D-111, D-134), and every CDI says so.
"""

from __future__ import annotations

import bisect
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
SUDDEN_QUANTILE = (
    0.975  # sudden: above this percentile of earlier adjusted CDIs (Uzair, 2026-12-11)
)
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
    merge_value: float | None, window_mean: float, past_values: np.ndarray, past_means: np.ndarray
) -> str:
    """``merge_value`` is the (size-adjusted) CDI of the merge at as_of, or None between merges or
    for a merge with no measured change. Only that merge can be sudden: its value is above the
    97.5th percentile of every earlier value (pre-demo design §1). The percentile replaced
    median + 2.5 scaled MAD, which flagged 9.5-27.8% of measured merges on five histories
    because their CDIs mix many small merges with a sizeable share of large ones."""
    if (
        merge_value is not None
        and past_values.size
        and merge_value > float(np.quantile(past_values, SUDDEN_QUANTILE))
    ):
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
        self,
        history: list[tuple[datetime, float]],
        window: str,
        as_of: datetime,
        *,
        own_merge: bool = True,
    ) -> str | None:
        """The window's state as of ``as_of`` (spec §5; D-053, D-114, FR13.4).

        ``history`` is (merged_at, CDI) oldest first. None below 30 merges up to ``as_of``; an
        empty window is stable; the merge at ``as_of`` is a Sudden Degradation Event when its own
        value is above the 97.5th percentile of the earlier values; otherwise the window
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
        at_merge = own_merge and times[-1] == as_of  # False: a merge with no measured change
        earlier = len(times) - 1 if at_merge else len(times)
        merge_value = float(values[-1]) if at_merge else None
        return _classify(merge_value, float(values[lo:].mean()), values[:earlier], means[:earlier])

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
            states.append(_classify(current, float(means[i]), values[:i], means[:i]))
        return states

    def size_adjusted_history(
        self,
        rows: list[tuple[datetime, float, int]],
        between: list[datetime],
        window: str,
    ) -> tuple[list[str | None], list[str | None]]:
        """States for every measured merge in ``rows`` ((merged_at, CDI, lines changed), oldest
        first) and for each time in ``between`` (merges with no measured change), on the
        size-adjusted CDI (pre-demo design §1).

        A merge is never inside its own size fit (pre-demo review #2): merge i is judged with the
        fit on the measured merges before it, at most the oldest 200, so from merge 201 on the
        fit is the same for all. A time in ``between`` uses the measured merges up to it.
        """
        n = len(rows)
        times = [t for t, _, _ in rows]
        cdis = np.array([v for _, v, _ in rows], dtype=float)
        design = np.column_stack([np.ones(n), np.log1p(np.array([k for *_, k in rows], float))])

        def adjusted(reference: int, upto: int) -> tuple[np.ndarray, np.ndarray]:
            coef = np.linalg.lstsq(design[:reference], cdis[:reference], rcond=None)[0]
            values = cdis[:upto] - design[:upto] @ coef
            return values, self._window_means(times[:upto], values, window)

        fixed = adjusted(REFERENCE_MERGES, n) if n > REFERENCE_MERGES else None
        states: list[str | None] = []
        for i in range(n):
            if i + 1 < MIN_HISTORY:
                states.append(None)
                continue
            values, means = fixed if i >= REFERENCE_MERGES else adjusted(i, i + 1)  # type: ignore[misc]
            states.append(_classify(float(values[i]), float(means[i]), values[:i], means[:i]))
        others: list[str | None] = []
        for t in between:
            k = bisect.bisect_right(times, t)
            if k < MIN_HISTORY:
                others.append(None)
                continue
            if fixed is not None and k > REFERENCE_MERGES:
                values, means = fixed[0][:k], fixed[1][:k]
            else:
                values, means = adjusted(min(k, REFERENCE_MERGES), k)
            lo = window_start(times[:k], window, t)
            if lo == k:
                others.append("stable")
                continue
            others.append(_classify(None, float(values[lo:].mean()), values, means))
        return states, others

    @staticmethod
    def size_adjusted(
        rows: list[tuple[datetime, float, int]],
    ) -> list[tuple[datetime, float]]:
        """(merged_at, CDI − (a + b·log(1 + lines changed))) for each (merged_at, CDI, lines)
        row, oldest first. a and b are fitted by least squares on the reference merges, the
        oldest 200 (or all while fewer exist), as the CDI parameters are (D-111's size control;
        pre-demo design §1)."""
        if not rows:
            return []
        cdis = np.array([v for _, v, _ in rows], dtype=float)
        size = np.log1p(np.array([n for _, _, n in rows], dtype=float))
        ref = slice(0, REFERENCE_MERGES)
        design = np.column_stack([np.ones(len(rows)), size])
        coef = np.linalg.lstsq(design[ref], cdis[ref], rcond=None)[0]
        residual = cdis - design @ coef
        return [(t, float(r)) for (t, _, _), r in zip(rows, residual, strict=True)]

    @staticmethod
    def _window_means(times: list[datetime], values: np.ndarray, window: str) -> np.ndarray:
        prefix = np.concatenate(([0.0], np.cumsum(values)))
        starts = np.array(_window_starts(times, window))
        ends = np.arange(1, len(values) + 1)
        return (prefix[ends] - prefix[starts]) / (ends - starts)
