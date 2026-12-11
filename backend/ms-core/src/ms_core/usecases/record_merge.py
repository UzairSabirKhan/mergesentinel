"""Recording merge history (SDD RecordMerge, AD-8/SQ-9; D-248, D-263, D-264; FR13.1–FR13.4).

The CLI records history only while TrainModel replays the default branch (D-263): each replayed
integration unit with no merge record gets one, with its raw component deltas and the
violating edges it introduced and resolved (the same policy check with base and head swapped).
Policies and configuration are read at the unit's parent, as a live change reads them at its
merge base (FR12.15). After the replay, ``finish`` fixes the CDI reference statistics (the oldest
200 merges, recomputed while fewer exist) and computes every merge's Limited-mode CDI.
"""

from __future__ import annotations

from dataclasses import dataclass

import ms_core.domain.debt.cdi as cdi
from ms_core.domain.config import Config
from ms_core.domain.debt.cdi import CdiCalculator, is_edge_violation
from ms_core.domain.policy.evaluator import PolicyEvaluator
from ms_core.domain.policy.layers import assign_layers
from ms_core.domain.risk.dataset import UnitReplay
from ms_core.domain.risk.features import is_supported_change
from ms_core.ports.git import GitRepositoryPort
from ms_core.ports.results import MergeRecord, ResultStorePort, ViolationEdge
from ms_core.usecases.analyze_change import load_policies


@dataclass(frozen=True)
class HistorySummary:
    merges_recorded: int
    total_merges: int


class HistoryRecorder:
    def __init__(self, git: GitRepositoryPort, store: ResultStorePort) -> None:
        self._git = git
        self._store = store
        self._evaluator = PolicyEvaluator()
        self._calculator = CdiCalculator()
        self.recorded = 0

    def on_unit(self, replay: UnitReplay) -> None:
        if self._store.find_merge(replay.unit.sha) is not None:
            return
        config, policy_set, _ = load_policies(self._git, replay.base)
        introduced = [
            v
            for v in self._evaluator.new_violations(
                policy_set, replay.base_graph, replay.head_graph, config
            )
            if is_edge_violation(v)
        ]
        resolved = [
            v.identity()
            for v in self._evaluator.new_violations(
                policy_set, replay.head_graph, replay.base_graph, config
            )
            if is_edge_violation(v)
        ]
        layers, _ = assign_layers(replay.head_graph.files | replay.base_graph.files, policy_set)
        edges = [
            ViolationEdge(
                v.rule_id, v.source, v.target, layers.get(v.source),
                None if v.rule_id.startswith("package:") else layers.get(v.target),
                v.severity, replay.unit.sha,
            )
            for v in introduced
        ]  # fmt: skip
        deltas = self._calculator.deltas(replay.deltas, introduced)
        lines = sum(c.added + c.deleted for c in replay.changed if is_supported_change(c))
        record = MergeRecord(
            replay.unit.sha, replay.base, replay.unit.merged_at, deltas, lines_changed=lines
        )
        self._store.save_merge(record, edges, resolved)
        self.recorded += 1

    def finish(self) -> HistorySummary:
        history = self._store.history()
        if not history:
            return HistorySummary(self.recorded, 0)
        current = self._store.current_cdi_parameters()
        stale = current is None or (
            current[1].reference_merges < cdi.REFERENCE_MERGES
            and len(history) > current[1].reference_merges
        )
        if stale:
            params = self._calculator.parameters_from([m.deltas for m in history])
            pid = self._store.save_cdi_parameters(params)
            todo = history
        else:
            pid, params = current  # type: ignore[misc]
            done = {sha for sha, _, _ in self._store.cdi_history()}
            todo = [m for m in history if m.sha not in done]
        for merge in todo:
            self._store.save_merge_cdi(
                merge.sha, self._calculator.compute(merge.deltas, params), pid
            )
        self._set_degradation_states(history)
        self._save_erosion_states(history)
        return HistorySummary(self.recorded, len(history))

    def _save_erosion_states(self, history: list[MergeRecord]) -> None:
        """Erosion per layer pair for every window, as of the latest merge, with the thresholds
        configured at that merge (spec §5)."""
        latest = max(history, key=lambda m: m.merged_at)
        config = load_policies(self._git, latest.sha)[0] if self._git is not None else Config()
        edges = self._store.edges()
        self._store.save_erosion_states([
            state
            for window in cdi.WINDOWS
            for state in self._evaluator.erosion(edges, history, window, latest.merged_at, config)
        ])  # fmt: skip

    def _set_degradation_states(self, history: list[MergeRecord]) -> None:
        """Each merge's 30-day state as of that merge (spec §5, §9). Only merges with a measured
        change form the statistics; a merge without one gets the state of that population's
        window as of its own time. Only changed states are written, so a retrain that adds
        nothing writes nothing."""
        measured = {m.sha: m for m in history if m.deltas.measured_change}
        cdis = sorted(self._store.cdi_history(), key=lambda row: row[1])
        rows = [(sha, t, v) for sha, t, v in cdis if sha in measured]
        adjusted = self._calculator.size_adjusted(
            [(t, v, measured[sha].lines_changed) for sha, t, v in rows]
        )
        states = dict(zip(
            (sha for sha, _, _ in rows),
            self._calculator.degradation_states(adjusted, "30d"),
            strict=True,
        ))  # fmt: skip
        stored = {m.sha: m.degradation_state for m in history}
        for sha, merged_at, _ in cdis:
            if sha in states:
                state = states[sha]
            else:  # no measured change: the window's state, never a sudden event of its own
                state = self._calculator.degradation_state(
                    adjusted, "30d", merged_at, own_merge=False
                )
            if stored.get(sha) != state:
                self._store.set_degradation_state(sha, state)
