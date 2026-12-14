"""Degradation states over rolling windows (Plan 03 Task 11; D-053, D-114, FR13.4; spec §5:
Sudden Degradation Event above median + 2.5 x scaled MAD, Leys et al. 2013; gradual = window
mean beyond 1 scaled MAD of the past window means; fewer than 30 merges → None)."""

import math
from datetime import UTC, datetime, timedelta

import pytest

from ms_core.adapters.memory_results import InMemoryResultStore
from ms_core.domain.debt.cdi import (
    GRADUAL_K,
    SUDDEN_QUANTILE,
    WINDOWS,
    CdiCalculator,
    CdiDeltas,
    window_start,
)
from ms_core.ports.results import MergeRecord
from ms_core.usecases.record_merge import HistoryRecorder

T0 = datetime(2024, 1, 1, tzinfo=UTC)
ZERO_DELTAS = CdiDeltas(0.0, 0.0, 0.0, 0.0)


def daily(values: list[float]) -> list[tuple[datetime, float]]:
    return [(T0 + timedelta(days=i), v) for i, v in enumerate(values)]


def noise(n: int) -> list[float]:
    return [0.1 if i % 2 else -0.1 for i in range(n)]


PERIOD = [0.5, -0.5, 0.25, -0.25, 0.125, -0.125, 0.0]  # every 7 consecutive merges sum to 0


def flat(n: int) -> list[float]:
    """Varying CDIs whose 7-merge window mean is exactly 0 (binary-exact values)."""
    return [PERIOD[i % 7] for i in range(n)]


def state(values: list[float], window: str = "7d", as_of: datetime | None = None) -> str | None:
    history = daily(values)
    return CdiCalculator().degradation_state(history, window, as_of or history[-1][0])


def test_windows() -> None:
    assert WINDOWS == ("7d", "30d", "90d", "last50")


def test_insufficient_history_none() -> None:
    assert state(noise(29)) is None
    assert state(flat(30)) == "stable"
    # merges after as_of do not count toward the 30
    assert state(noise(40), as_of=T0 + timedelta(days=28)) is None


def test_empty_window_stable() -> None:
    assert state(noise(40) + [5.0], as_of=T0 + timedelta(days=80)) == "stable"


@pytest.mark.atc("ATC-26")
def test_spike_is_sudden_event() -> None:
    assert state(noise(40) + [5.0]) == "sudden_degradation_event"


def test_sudden_is_per_merge() -> None:
    """Only the merge whose own CDI crosses the line is sudden (Uzair, final review): six days
    later the spike still lifts the window mean, which reads as gradual, not sudden."""
    assert state(noise(40) + [5.0] + noise(6)) == "gradually_degrading"
    # a merge without a CDI of its own at as_of (between merges) is never sudden
    assert state(noise(40) + [5.0], as_of=T0 + timedelta(days=40, hours=12)) != (
        "sudden_degradation_event"
    )


@pytest.mark.atc("ATC-27")
def test_rising_mean_gradual() -> None:
    assert state(noise(40) + [0.3] * 7) == "gradually_degrading"


def test_falling_mean_improving() -> None:
    assert state(noise(40) + [-0.3] * 7) == "improving"


def test_noise_is_stable() -> None:
    assert state(flat(60)) == "stable"
    assert state([0.0] * 40) == "stable"  # S = 0: strict comparison against M
    # Window means that wobble by about 1 scaled MAD stay stable under the 2-MAD band
    # (Uzair, final review): alternating +-0.1 with an odd window used to read as gradual.
    assert GRADUAL_K == 2.0
    assert state(noise(60)) == "stable"


def test_last50_window() -> None:
    """last50 counts merges; the others count days, (as_of - d, as_of]."""
    times = [t for t, _ in daily(noise(80))]
    as_of = times[-1]
    assert window_start(times, "last50", as_of) == 30
    assert window_start(times, "30d", as_of) == 50
    assert window_start(times, "7d", as_of) == 73
    assert window_start(times, "7d", as_of + timedelta(days=30)) == 80  # empty window
    assert state(noise(80), "last50") == "stable"


def test_unknown_window_rejected() -> None:
    with pytest.raises(ValueError, match="window"):
        state(noise(40), "14d")


def test_states_for_every_position_match_single_calls() -> None:
    history = daily(noise(40) + [0.3] * 7 + [5.0] + noise(3))
    calc = CdiCalculator()
    assert calc.degradation_states(history, "30d") == [
        calc.degradation_state(history[: i + 1], "30d", t) for i, (t, _) in enumerate(history)
    ]


def test_finish_sets_30_day_state_per_merge() -> None:
    store = InMemoryResultStore()
    for i in range(35):
        deltas = CdiDeltas(float(i % 3) + 1.0, 0.0, 0.0, 0.0)  # every merge has a change
        record = MergeRecord(f"m{i:02}", "p", T0 + timedelta(days=i), deltas)
        store.save_merge(record, [], [])
    HistoryRecorder(None, store).finish()  # type: ignore[arg-type]
    states = [m.degradation_state for m in store.history()]
    assert states[:29] == [None] * 29
    assert all(s is not None for s in states[29:])


def test_finish_ignores_merges_without_measured_change() -> None:
    """Merges whose four deltas are all zero (docs, CI, tests outside the analysed languages)
    share one CDI; with them in the statistics the MAD collapses to 0 and every code merge reads
    as a Sudden Degradation Event (final review C1). They are recorded, stay out of the
    statistics, and get the state of the code merges' window as of their own time."""
    store = InMemoryResultStore()
    for i in range(100):
        if i % 3 == 0:  # 34 merges with code changes, complexity cycling 1..5
            deltas = CdiDeltas(1.0 + (i // 3) % 5, 0.0, 0.0, 0.0)
        else:
            deltas = ZERO_DELTAS
        store.save_merge(MergeRecord(f"m{i:03}", "p", T0 + timedelta(days=i), deltas), [], [])
    HistoryRecorder(None, store).finish()  # type: ignore[arg-type]
    history = store.history()
    states = [m.degradation_state for m in history]
    assert "sudden_degradation_event" not in states
    code = [m for m in history if m.deltas != ZERO_DELTAS]
    thirtieth = code[29].merged_at
    assert all(m.degradation_state is None for m in history if m.merged_at < thirtieth)
    assert all(m.degradation_state is not None for m in history if m.merged_at >= thirtieth)


def test_no_measured_merges_gives_no_states() -> None:
    assert CdiCalculator().degradation_states([], "30d") == []


# --- Size-adjusted CDI with a percentile rule (Uzair, 2026-12-11; pre-demo design §1) ----------


def test_sudden_is_above_the_975th_percentile_of_past_values() -> None:
    assert SUDDEN_QUANTILE == 0.975
    assert state(noise(40) + [0.1]) != "sudden_degradation_event"  # equals the past maximum
    assert state(noise(40) + [0.11]) == "sudden_degradation_event"


def test_frequent_large_merges_are_not_sudden() -> None:
    """Two populations (many small merges, some large ones), as on express: a large merge is
    ordinary there. Median + 2.5 scaled MAD called it sudden; the percentile does not."""
    values = [1.0 if i % 4 == 0 else (0.01 if i % 2 else -0.01) for i in range(40)]
    assert state(values + [1.0]) != "sudden_degradation_event"


def test_size_adjustment_removes_what_size_explains() -> None:
    calc = CdiCalculator()
    sizes = [10, 40, 200, 3, 900, 25, 60]
    rows = [(T0 + timedelta(days=i), 0.05 + 0.2 * math.log1p(n), n) for i, n in enumerate(sizes)]
    adjusted = calc.size_adjusted(rows)
    assert [t for t, _ in adjusted] == [t for t, _, _ in rows]
    assert all(abs(v) < 1e-9 for _, v in adjusted)
    # the fit uses the reference merges only (the oldest 200), then applies to every merge
    ref = [(T0 + timedelta(days=i), 0.05 + 0.2 * math.log1p(sizes[i % 7]), sizes[i % 7])
           for i in range(200)]  # fmt: skip
    late = ref + [(T0 + timedelta(days=400), 5.0, 10)]
    assert calc.size_adjusted(late)[-1][1] == pytest.approx(5.0 - (0.05 + 0.2 * math.log1p(10)))
    assert calc.size_adjusted([]) == []


def test_big_merge_typical_for_its_size_is_not_sudden() -> None:
    """The largest CDI ever, but no larger than its size predicts: not sudden after adjustment;
    a merge far above its size's prediction is."""
    sizes = [10 + (i * 37) % 400 for i in range(60)]
    rows = [(T0 + timedelta(days=i), 0.1 * math.log1p(n) + (0.01 if i % 2 else -0.01), n)
            for i, n in enumerate(sizes)]  # fmt: skip
    calc = CdiCalculator()
    big = rows + [(T0 + timedelta(days=60), 0.1 * math.log1p(100_000), 100_000)]
    adjusted = calc.size_adjusted(big)
    assert big[-1][1] == max(v for _, v, _ in big)
    assert calc.degradation_states(adjusted, "30d")[-1] != "sudden_degradation_event"
    odd = rows + [(T0 + timedelta(days=60), 0.1 * math.log1p(20) + 1.0, 20)]
    assert calc.degradation_states(calc.size_adjusted(odd), "30d")[-1] == "sudden_degradation_event"


def test_unchanged_merge_sharing_a_timestamp_is_not_sudden() -> None:
    """A merge with no measured change takes the window's state but never a sibling's sudden
    event, even at the same second (whole-codebase review minor)."""
    store = InMemoryResultStore()
    for i in range(40):
        deltas = CdiDeltas(1.0 + i % 5, 0.0, 0.0, 0.0)
        store.save_merge(
            MergeRecord(f"m{i:03}", "p", T0 + timedelta(days=i), deltas, None, 50), [], []
        )
    spike_time = T0 + timedelta(days=40)
    store.save_merge(
        MergeRecord("spike", "p", spike_time, CdiDeltas(90.0, 9.0, 0.0, 0.0), None, 50), [], []
    )
    store.save_merge(MergeRecord("docs", "p", spike_time, ZERO_DELTAS, None, 0), [], [])
    HistoryRecorder(None, store).finish()  # type: ignore[arg-type]
    states = {m.sha: m.degradation_state for m in store.history()}
    assert states["spike"] == "sudden_degradation_event"
    assert states["docs"] not in (None, "sudden_degradation_event")


def _young_history_with_outlier() -> list[tuple[datetime, float, int]]:
    """40 measured merges of 10-50 lines whose CDI follows their size, then one huge merge far
    above what its size predicts (8 noise widths)."""
    rows = [(T0 + timedelta(days=i), 0.1 * math.log1p(10 + i) + (0.01 if i % 2 else -0.01), 10 + i)
            for i in range(40)]  # fmt: skip
    rows.append((T0 + timedelta(days=40), 0.1 * math.log1p(20_000) + 0.08, 20_000))
    return rows


def test_merge_is_never_inside_its_own_size_fit() -> None:
    """With fewer than 200 measured merges the judged merge sat inside its own reference fit; a
    huge merge then pulled the line onto itself and hid (pre-demo review #2). Each merge is now
    judged with a fit on the measured merges before it (at most the oldest 200)."""
    rows = _young_history_with_outlier()
    calc = CdiCalculator()
    hidden = calc.degradation_states(calc.size_adjusted(rows), "30d")[-1]
    assert hidden != "sudden_degradation_event"  # the old way: the outlier fits itself
    states, _ = calc.size_adjusted_history(rows, [], "30d")
    assert states[-1] == "sudden_degradation_event"
    assert states[:29] == [None] * 29


def test_size_adjusted_history_matches_single_states_once_the_fit_is_fixed() -> None:
    """From the 201st measured merge on, the fit is the oldest 200 for every merge, so the
    history equals the plain functions applied to the adjusted values."""
    rows = [(T0 + timedelta(hours=6 * i), 0.1 * math.log1p(5 + (i * 37) % 300)
             + (0.02 if i % 3 else -0.01), 5 + (i * 37) % 300) for i in range(260)]  # fmt: skip
    calc = CdiCalculator()
    states, between = calc.size_adjusted_history(rows, [rows[-1][0] + timedelta(hours=1)], "30d")
    adjusted = calc.size_adjusted(rows)
    assert states[201:] == calc.degradation_states(adjusted, "30d")[201:]
    assert between == [calc.degradation_state(adjusted, "30d", rows[-1][0] + timedelta(hours=1),
                                              own_merge=False)]  # fmt: skip
