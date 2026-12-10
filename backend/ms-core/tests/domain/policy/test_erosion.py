"""Erosion per layer pair from the violating-edge ledger (Plan 03 Task 12; D-096, D-264, FR13.3;
spec §5: flow = introduced − resolved in the window, > 0 eroding, < 0 recovering; stock = open at
the window's end; fewer than 30 merges → not classified)."""

from datetime import UTC, datetime, timedelta

from ms_core.adapters.memory_results import InMemoryResultStore
from ms_core.domain.config import Config
from ms_core.domain.debt.cdi import CdiDeltas
from ms_core.domain.policy.evaluator import PolicyEvaluator
from ms_core.ports.results import ErosionState, MergeRecord, ViolationEdge
from ms_core.usecases.record_merge import HistoryRecorder

T0 = datetime(2024, 1, 1, tzinfo=UTC)
ZERO = CdiDeltas(0.0, 0.0, 0.0, 0.0)


def merges(n: int) -> list[MergeRecord]:
    return [MergeRecord(f"m{i:02}", "p", T0 + timedelta(days=i), ZERO) for i in range(n)]


def edge(n: int, src: str | None, dst: str | None, introduced: int, resolved: int | None = None,
         rule: str = "deny:a") -> ViolationEdge:  # fmt: skip
    return ViolationEdge(rule, f"s{n}.py", f"t{n}.py", src, dst, "high", f"m{introduced:02}",
                         None if resolved is None else f"m{resolved:02}")  # fmt: skip


EDGES = [
    edge(1, "api", "data", 5),
    edge(2, "api", "data", 35),
    edge(3, "api", "data", 36, resolved=38),
    edge(4, "service", "api", 10, resolved=37),
]


def states(window: str, day: int, config: Config | None = None, n: int = 40,
           edges: list[ViolationEdge] = EDGES) -> list[ErosionState]:  # fmt: skip
    return PolicyEvaluator().erosion(edges, merges(n), window, T0 + timedelta(days=day),
                                     config or Config())  # fmt: skip


def test_flow_and_stock() -> None:
    assert states("7d", 39) == [
        ErosionState("api", "data", "7d", 1, 2, "eroding", "m39"),
        ErosionState("service", "api", "7d", -1, 0, "recovering", "m39"),
    ]
    assert states("90d", 39) == [
        ErosionState("api", "data", "90d", 2, 2, "eroding", "m39"),
        ErosionState("service", "api", "90d", 0, 0, "stable", "m39"),
    ]
    # as of day 37, the day-38 resolution has not happened and the day-37 one has
    assert states("7d", 37) == [
        ErosionState("api", "data", "7d", 2, 3, "eroding", "m37"),
        ErosionState("service", "api", "7d", -1, 0, "recovering", "m37"),
    ]


def test_last50_window() -> None:
    found = states("last50", 69, n=70)  # positions 20..69: e1 (m05) and e4 (m10) are older
    assert found == [
        ErosionState("api", "data", "last50", 1, 2, "eroding", "m69"),
        ErosionState("service", "api", "last50", -1, 0, "recovering", "m69"),
    ]


def test_package_edges_excluded_from_pairs() -> None:
    package = [edge(9, "api", None, 36, rule="package:api"), edge(8, None, "data", 36)]
    assert states("7d", 39, edges=package) == []


def test_thresholds_from_config() -> None:
    config = Config(erosion_eroding_above=1, erosion_recovering_below=-1)
    assert [s.state for s in states("7d", 39, config)] == ["stable", "stable"]


def test_insufficient_history_empty() -> None:
    assert states("7d", 39, n=29) == []
    assert states("7d", 20) == []  # 21 merges up to as_of


def test_finish_saves_erosion_states_for_all_windows() -> None:
    store = InMemoryResultStore()
    for record in merges(35):
        introduced = [edge(1, "api", "data", 0)] if record.sha == "m33" else []
        store.save_merge(record, introduced, [])
    HistoryRecorder(None, store).finish()  # type: ignore[arg-type]
    assert [(s.window, s.flow, s.stock, s.state, s.as_of) for s in store.erosion_states()] == [
        ("7d", 1, 1, "eroding", "m34"),
        ("30d", 1, 1, "eroding", "m34"),
        ("90d", 1, 1, "eroding", "m34"),
        ("last50", 1, 1, "eroding", "m34"),
    ]
