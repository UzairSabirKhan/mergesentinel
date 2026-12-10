"""An in-memory ResultStorePort with the SQLite adapter's semantics, for core tests and callers
without a database. The CLI's SqliteResultStore persists the same data (SDD 3.5.6)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from ms_core.domain.debt.cdi import CdiParameters, CdiRecord
from ms_core.ports.results import ErosionState, MergeRecord, ReportRecord, ViolationEdge


class InMemoryResultStore:
    def __init__(self) -> None:
        self.merges: list[MergeRecord] = []
        self._edges: list[ViolationEdge] = []
        self.parameters: list[tuple[str, CdiParameters]] = []
        self.cdi: dict[str, tuple[CdiRecord, str]] = {}
        self.erosion: list[ErosionState] = []
        self.runs: list = []
        self.reports: list[ReportRecord] = []

    def last_recorded_commit(self) -> str | None:
        return self.merges[-1].sha if self.merges else None

    def find_merge(self, sha: str) -> MergeRecord | None:
        return next((m for m in self.merges if m.sha == sha), None)

    def save_merge(
        self,
        record: MergeRecord,
        introduced: list[ViolationEdge],
        resolved: list[tuple[str, str, str]],
    ) -> None:
        if self.find_merge(record.sha) is not None:
            return
        self.merges.append(record)
        for identity in resolved:
            for i, edge in enumerate(self._edges):
                if edge.identity() == identity and edge.resolved is None:
                    self._edges[i] = replace(edge, resolved=record.sha)
        open_ids = {e.identity() for e in self._edges if e.resolved is None}
        for edge in introduced:
            if edge.identity() not in open_ids:
                self._edges.append(replace(edge, introduced=record.sha, resolved=None))
                open_ids.add(edge.identity())

    def history(self) -> list[MergeRecord]:
        return list(self.merges)

    def edges(self) -> list[ViolationEdge]:
        return list(self._edges)

    def current_cdi_parameters(self) -> tuple[str, CdiParameters] | None:
        return self.parameters[-1] if self.parameters else None

    def save_cdi_parameters(self, parameters: CdiParameters) -> str:
        pid = f"p{len(self.parameters) + 1}"
        self.parameters.append((pid, parameters))
        return pid

    def save_merge_cdi(self, sha: str, record: CdiRecord, parameters_id: str) -> None:
        if self.find_merge(sha) is None:
            raise KeyError(f"no merge record for {sha}")
        self.cdi[sha] = (record, parameters_id)

    def cdi_history(self) -> list[tuple[str, datetime, float]]:
        return [
            (m.sha, m.merged_at, self.cdi[m.sha][0].value) for m in self.merges if m.sha in self.cdi
        ]

    def set_degradation_state(self, sha: str, state: str | None) -> None:
        self.merges = [
            replace(m, degradation_state=state) if m.sha == sha else m for m in self.merges
        ]

    def save_erosion_states(self, states: list[ErosionState]) -> None:
        self.erosion = list(states)

    def erosion_states(self) -> list[ErosionState]:
        return list(self.erosion)

    def save_training_run(self, run: object, manifest: dict | None) -> None:
        self.runs.append(run)

    def save_report(self, report: ReportRecord) -> str:
        self.reports.append(report)
        return f"r{len(self.reports)}"
