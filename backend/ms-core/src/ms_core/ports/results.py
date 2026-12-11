"""ResultStorePort: where the core saves and reads results and history (SDD CD-5, 3.5; D-248,
D-264, D-266). The hosted platform implements it on PostgreSQL, the CLI on SQLite.

The records are plain data defined here, so the port never depends on a use case.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, runtime_checkable

from ms_core.domain.debt.cdi import CdiDeltas, CdiParameters, CdiRecord


@dataclass(frozen=True)
class MergeRecord:
    sha: str
    parent: str
    merged_at: datetime
    deltas: CdiDeltas  # raw component deltas (kept so the CDI can be recomputed)
    degradation_state: str | None = None
    lines_changed: int = 0  # added + deleted in analysed files: the size adjusted for (§1)


@dataclass(frozen=True)
class ViolationEdge:
    rule_id: str
    source_file: str
    target_file: str
    source_layer: str | None
    target_layer: str | None
    severity: str
    introduced: str  # merge sha
    resolved: str | None = None  # merge sha

    def identity(self) -> tuple[str, str, str]:
        return (self.rule_id, self.source_file, self.target_file)


@dataclass(frozen=True)
class ErosionState:
    source_layer: str
    target_layer: str
    window: str
    flow: int
    stock: int
    state: str  # eroding, stable or recovering
    as_of: str  # merge sha


@dataclass(frozen=True)
class ReportViolation:
    rule_id: str
    severity: str
    source_file: str
    line: int | None
    target_file: str | None
    message: str
    suggested_fix: str | None


@dataclass(frozen=True)
class ReportRecord:
    """One stored governance report (SDD Table 3.19; CLI ``reports``, Table 3.31)."""

    branch: str
    base_sha: str
    head_sha: str
    model_version: str | None
    risk_probability: float | None
    risk_band: str | None
    top_contributions: list
    change_impact: dict
    cdi_value: float | None  # None when the CDI is unavailable (no retrain yet)
    cdi_mode: str | None
    cdi_provisional: bool | None
    cdi_deltas: dict | None
    quality_category: str | None
    reviewers: list
    summary: dict
    config_errors: list | None
    violations: list[ReportViolation] = field(default_factory=list)


@runtime_checkable
class ResultStorePort(Protocol):
    def last_recorded_commit(self) -> str | None: ...

    def find_merge(self, sha: str) -> MergeRecord | None: ...

    def save_merge(
        self,
        record: MergeRecord,
        introduced: list[ViolationEdge],
        resolved: list[tuple[str, str, str]],
    ) -> None: ...

    def history(self) -> list[MergeRecord]: ...

    def edges(self) -> list[ViolationEdge]: ...

    def current_cdi_parameters(self) -> tuple[str, CdiParameters] | None: ...

    def save_cdi_parameters(self, parameters: CdiParameters) -> str: ...

    def save_merge_cdi(self, sha: str, record: CdiRecord, parameters_id: str) -> None: ...

    def cdi_history(self) -> list[tuple[str, datetime, float]]: ...

    def set_degradation_state(self, sha: str, state: str | None) -> None: ...

    def save_erosion_states(self, states: list[ErosionState]) -> None: ...

    def save_training_run(self, run: object, manifest: dict | None) -> None: ...

    def save_report(self, report: ReportRecord) -> str: ...
