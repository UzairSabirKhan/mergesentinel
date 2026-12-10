"""Degradation states over rolling windows (Plan 03 Task 11; D-053, D-114, FR13.4; spec §5:
Sudden Degradation Event above median + 2.5 x scaled MAD, Leys et al. 2013; gradual = window
mean beyond 1 scaled MAD of the past window means; fewer than 30 merges → None)."""

from datetime import UTC, datetime, timedelta

import pytest

from ms_core.adapters.memory_results import InMemoryResultStore
from ms_core.domain.debt.cdi import (
    GRADUAL_K,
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
