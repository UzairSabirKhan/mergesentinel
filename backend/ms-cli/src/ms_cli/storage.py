"""CLI storage: one SQLite file and the model files in ``.git/mergesentinel/`` (SDD 3.5.6;
D-197, D-266, D-267).

The tables follow SDD Table 3.31, which reuses the hosted columns (Tables 3.19–3.28) without
organization or repository columns. Two columns are CLI additions, both recorded in the Plan 03
ledger: ``merge_records.raw_deltas`` (the raw component deltas, so a CDI can be recomputed when
the reference statistics change) and ``cdi_parameters.reference_merges`` (how many merges the
statistics used, so they freeze at 200). Ids are random hex text, JSON is stored as text and
times as ISO-8601 UTC text. Foreign keys are enforced on every connection.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from ms_core.adapters.model_files import ModelFileStore
from ms_core.domain.debt.cdi import CdiDeltas, CdiParameters, CdiRecord
from ms_core.domain.risk.model import RiskModel
from ms_core.ports.results import ErosionState, MergeRecord, ReportRecord, ViolationEdge

SCHEMA_VERSION = "2"  # 2: merge_records.lines_changed (pre-demo design §1)

_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE risk_models (
    id TEXT PRIMARY KEY,
    version TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('training', 'active', 'uncalibrated', 'retired')),
    feature_schema_version TEXT NOT NULL,
    trained_at TEXT NOT NULL,
    model_path TEXT NOT NULL,
    calibration_path TEXT,
    uncalibrated_reason TEXT,
    importance TEXT NOT NULL,
    calibration_curve TEXT
);
CREATE UNIQUE INDEX one_active_model ON risk_models (status) WHERE status = 'active';
CREATE TABLE training_runs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    trigger_type TEXT NOT NULL CHECK (trigger_type = 'cli'),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    model_type TEXT CHECK (model_type IN ('baseline', 'repository_specific')),
    training_changes INTEGER,
    positives INTEGER,
    manifest TEXT,
    failure_reason TEXT,
    produced_model_id TEXT REFERENCES risk_models (id)
);
CREATE UNIQUE INDEX one_running_training ON training_runs (status) WHERE status = 'running';
CREATE TABLE merge_records (
    id TEXT PRIMARY KEY,
    integration_commit_sha TEXT NOT NULL UNIQUE,
    parent_sha TEXT NOT NULL,
    merged_at TEXT NOT NULL,
    degradation_state TEXT CHECK (degradation_state IN
        ('improving', 'stable', 'gradually_degrading', 'sudden_degradation_event')),
    raw_deltas TEXT NOT NULL,
    lines_changed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX merge_records_by_time ON merge_records (merged_at);
CREATE TABLE cdi_parameters (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL CHECK (mode = 'limited'),
    means TEXT NOT NULL,
    std_devs TEXT NOT NULL,
    weights TEXT NOT NULL,
    provisional INTEGER NOT NULL,
    reference_merges INTEGER NOT NULL,
    computed_at TEXT NOT NULL
);
CREATE TABLE merge_cdi (
    merge_id TEXT NOT NULL REFERENCES merge_records (id) ON DELETE CASCADE,
    mode TEXT NOT NULL CHECK (mode = 'limited'),
    deltas TEXT NOT NULL,
    cdi REAL NOT NULL,
    provisional INTEGER NOT NULL,
    parameters_id TEXT NOT NULL REFERENCES cdi_parameters (id),
    PRIMARY KEY (merge_id, mode)
);
CREATE TABLE violation_edges (
    id TEXT PRIMARY KEY,
    rule_id TEXT NOT NULL,
    source_file TEXT NOT NULL,
    target_file TEXT NOT NULL,
    source_layer TEXT,
    target_layer TEXT,
    severity TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    introduced_merge_id TEXT NOT NULL REFERENCES merge_records (id),
    resolved_merge_id TEXT REFERENCES merge_records (id)
);
CREATE UNIQUE INDEX one_open_edge ON violation_edges (rule_id, source_file, target_file)
    WHERE resolved_merge_id IS NULL;
CREATE INDEX edges_by_pair ON violation_edges (source_layer, target_layer);
CREATE TABLE erosion_states (
    source_layer TEXT NOT NULL,
    target_layer TEXT NOT NULL,
    time_window TEXT NOT NULL,
    flow INTEGER NOT NULL,
    stock INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('eroding', 'stable', 'recovering')),
    as_of_merge_id TEXT NOT NULL REFERENCES merge_records (id),
    PRIMARY KEY (source_layer, target_layer, time_window)
);
CREATE TABLE reports (
    id TEXT PRIMARY KEY,
    branch TEXT NOT NULL,
    base_sha TEXT NOT NULL,
    head_sha TEXT NOT NULL,
    model_version TEXT,
    risk_probability REAL,
    risk_band TEXT CHECK (risk_band IN ('low', 'medium', 'high', 'critical')),
    top_contributions TEXT NOT NULL,
    change_impact TEXT NOT NULL,
    cdi_value REAL,
    cdi_mode TEXT CHECK (cdi_mode = 'limited'),
    cdi_provisional INTEGER,
    cdi_deltas TEXT,
    quality_category TEXT CHECK (quality_category IN ('low', 'medium', 'high')),
    reviewers TEXT NOT NULL,
    summary TEXT NOT NULL,
    config_errors TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE report_violations (
    id TEXT PRIMARY KEY,
    report_id TEXT NOT NULL REFERENCES reports (id) ON DELETE CASCADE,
    rule_id TEXT NOT NULL,
    severity TEXT NOT NULL,
    source_file TEXT NOT NULL,
    line INTEGER,
    target_file TEXT,
    message TEXT NOT NULL,
    suggested_fix TEXT
);
"""


class UnsupportedSchema(Exception):
    """The results database was written by another version of msentinel."""


def _text(value: str | None) -> str | None:
    """SQLite text must be valid UTF-8; a path that is not (surrogate-escaped by git_cli) is
    stored with its undecodable bytes written as \\xNN, as the CLI prints it."""
    if value is None:
        return None
    return value.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")


def _id() -> str:
    return uuid.uuid4().hex


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _dt(text: str) -> datetime:
    return datetime.fromisoformat(text)


class SqliteResultStore:
    """ResultStorePort and ModelRegistry for the CLI."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._open()
        except sqlite3.DatabaseError as exc:  # not SQLite, or SQLite not made by msentinel
            self.connection.close()
            raise UnsupportedSchema(
                f"results database cannot be used ({exc}); "
                f"delete {self.path} and run msentinel retrain"
            ) from exc

    def _open(self) -> None:
        self.connection = sqlite3.connect(self.path, timeout=30)
        self.connection.execute("PRAGMA foreign_keys = ON")
        existing = self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'"
        ).fetchone()
        if existing is None:
            with self.connection:
                self.connection.executescript(_SCHEMA)
                self.connection.execute(
                    "INSERT INTO meta (key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,)
                )
            self.connection.execute("PRAGMA foreign_keys = ON")  # executescript commits
        row = self.connection.execute(
            "SELECT value FROM meta WHERE key='schema_version'"
        ).fetchone()
        found = row[0] if row else "unknown"
        if found != SCHEMA_VERSION:
            self.connection.close()
            raise UnsupportedSchema(
                f"results database schema {found} is not supported; "
                f"delete {self.path} and run msentinel retrain"
            )

    # ModelRegistry -------------------------------------------------------------------------

    def active_version(self) -> str | None:
        row = self.connection.execute(
            "SELECT version FROM risk_models WHERE status='active'"
        ).fetchone()
        return row[0] if row else None

    def record_model(
        self,
        model: RiskModel,
        status: str,
        reason: str | None,
        model_path: str,
        calibration_path: str | None,
    ) -> None:
        with self.connection:
            current = self.connection.execute(
                "SELECT status FROM risk_models WHERE version=?", (model.version,)
            ).fetchone()
            if current is not None and current[0] == "active":
                return  # re-saving the active version changes nothing
            self.connection.execute(
                "UPDATE risk_models SET status='retired' "
                "WHERE status='uncalibrated' AND version<>?",
                (model.version,),
            )  # SD-3: an uncalibrated model is retired when a newer model is saved
            curve = model.manifest.get("calibration_curve")
            values = (
                status, model.schema_version, _now(), model_path, calibration_path, reason,
                json.dumps(model.importance, sort_keys=True),
                None if curve is None else json.dumps(curve),
            )  # fmt: skip
            if current is None:
                self.connection.execute(
                    "INSERT INTO risk_models (id, version, status, feature_schema_version, "
                    "trained_at, model_path, calibration_path, uncalibrated_reason, importance, "
                    "calibration_curve) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (_id(), model.version, *values),
                )
            else:
                self.connection.execute(
                    "UPDATE risk_models SET status=?, feature_schema_version=?, trained_at=?, "
                    "model_path=?, calibration_path=?, uncalibrated_reason=?, importance=?, "
                    "calibration_curve=? WHERE version=?",
                    (*values, model.version),
                )

    def set_active(self, version: str) -> None:
        with self.connection:  # one transaction: SQLite applies both updates atomically (D-267)
            self.connection.execute(
                "UPDATE risk_models SET status='retired' WHERE status='active' AND version<>?",
                (version,),
            )
            self.connection.execute(
                "UPDATE risk_models SET status='active' WHERE version=?", (version,)
            )

    def trained_at(self, version: str) -> str | None:
        row = self.connection.execute(
            "SELECT trained_at FROM risk_models WHERE version=?", (version,)
        ).fetchone()
        return row[0] if row else None

    # Merge history -------------------------------------------------------------------------

    def _merge_id(self, sha: str) -> str | None:
        row = self.connection.execute(
            "SELECT id FROM merge_records WHERE integration_commit_sha=?", (sha,)
        ).fetchone()
        return row[0] if row else None

    def last_recorded_commit(self) -> str | None:
        row = self.connection.execute(
            "SELECT integration_commit_sha FROM merge_records ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        return row[0] if row else None

    @staticmethod
    def _merge(row: tuple) -> MergeRecord:
        sha, parent, merged_at, state, raw, lines = row
        deltas = CdiDeltas(**json.loads(raw))
        return MergeRecord(sha, parent, _dt(merged_at), deltas, state, lines)

    def find_merge(self, sha: str) -> MergeRecord | None:
        row = self.connection.execute(
            "SELECT integration_commit_sha, parent_sha, merged_at, degradation_state, raw_deltas, "
            "lines_changed "
            "FROM merge_records WHERE integration_commit_sha=?",
            (sha,),
        ).fetchone()
        return self._merge(row) if row else None

    def save_merge(
        self,
        record: MergeRecord,
        introduced: list[ViolationEdge],
        resolved: list[tuple[str, str, str]],
    ) -> None:
        if self._merge_id(record.sha) is not None:
            return  # each integration commit is recorded once
        merge_id = _id()
        with self.connection:
            self.connection.execute(
                "INSERT INTO merge_records (id, integration_commit_sha, parent_sha, merged_at, "
                "degradation_state, raw_deltas, lines_changed) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (merge_id, record.sha, record.parent, record.merged_at.isoformat(),
                 record.degradation_state, json.dumps(record.deltas.as_dict(), sort_keys=True),
                 record.lines_changed),
            )  # fmt: skip
            for rule_id, source, target in resolved:
                self.connection.execute(
                    "UPDATE violation_edges SET resolved_merge_id=? WHERE rule_id=? AND "
                    "source_file=? AND target_file=? AND resolved_merge_id IS NULL",
                    (merge_id, rule_id, _text(source), _text(target)),
                )
            for edge in introduced:
                self.connection.execute(
                    "INSERT OR IGNORE INTO violation_edges (id, rule_id, source_file, target_file, "
                    "source_layer, target_layer, severity, introduced_merge_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (_id(), edge.rule_id, _text(edge.source_file), _text(edge.target_file),
                     edge.source_layer, edge.target_layer, edge.severity, merge_id),
                )  # fmt: skip

    def history(self) -> list[MergeRecord]:
        rows = self.connection.execute(
            "SELECT integration_commit_sha, parent_sha, merged_at, degradation_state, raw_deltas, "
            "lines_changed "
            "FROM merge_records ORDER BY rowid"
        ).fetchall()
        return [self._merge(r) for r in rows]

    def edges(self) -> list[ViolationEdge]:
        rows = self.connection.execute(
            "SELECT e.rule_id, e.source_file, e.target_file, e.source_layer, e.target_layer, "
            "e.severity, i.integration_commit_sha, r.integration_commit_sha "
            "FROM violation_edges e JOIN merge_records i ON e.introduced_merge_id = i.id "
            "LEFT JOIN merge_records r ON e.resolved_merge_id = r.id ORDER BY e.rowid"
        ).fetchall()
        return [ViolationEdge(*row) for row in rows]

    # CDI -------------------------------------------------------------------------------------

    def current_cdi_parameters(self) -> tuple[str, CdiParameters] | None:
        row = self.connection.execute(
            "SELECT id, means, std_devs, weights, provisional, reference_merges "
            "FROM cdi_parameters ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        pid, means, sds, weights, provisional, reference = row
        params = CdiParameters(
            json.loads(means), json.loads(sds), json.loads(weights), bool(provisional), reference
        )
        return pid, params

    def save_cdi_parameters(self, parameters: CdiParameters) -> str:
        pid = _id()
        with self.connection:
            self.connection.execute(
                "INSERT INTO cdi_parameters (id, mode, means, std_devs, weights, provisional, "
                "reference_merges, computed_at) VALUES (?, 'limited', ?, ?, ?, ?, ?, ?)",
                (pid, json.dumps(parameters.means, sort_keys=True),
                 json.dumps(parameters.std_devs, sort_keys=True),
                 json.dumps(parameters.weights, sort_keys=True), int(parameters.provisional),
                 parameters.reference_merges, _now()),
            )  # fmt: skip
        return pid

    def save_merge_cdi(self, sha: str, record: CdiRecord, parameters_id: str) -> None:
        merge_id = self._merge_id(sha)
        if merge_id is None:
            raise KeyError(f"no merge record for {sha}")
        deltas = {"raw": record.raw.as_dict(), "standardised": record.standardised}
        with self.connection:
            self.connection.execute(
                "INSERT OR REPLACE INTO merge_cdi (merge_id, mode, deltas, cdi, provisional, "
                "parameters_id) VALUES (?, ?, ?, ?, ?, ?)",
                (merge_id, record.mode, json.dumps(deltas, sort_keys=True), record.value,
                 int(record.provisional), parameters_id),
            )  # fmt: skip

    def cdi_history(self) -> list[tuple[str, datetime, float]]:
        rows = self.connection.execute(
            "SELECT m.integration_commit_sha, m.merged_at, c.cdi FROM merge_records m "
            "JOIN merge_cdi c ON c.merge_id = m.id AND c.mode = 'limited' ORDER BY m.rowid"
        ).fetchall()
        return [(sha, _dt(at), cdi) for sha, at, cdi in rows]

    def set_degradation_state(self, sha: str, state: str | None) -> None:
        with self.connection:
            self.connection.execute(
                "UPDATE merge_records SET degradation_state=? WHERE integration_commit_sha=?",
                (state, sha),
            )

    def save_erosion_states(self, states: list[ErosionState]) -> None:
        with self.connection:
            self.connection.execute("DELETE FROM erosion_states")
            for s in states:
                self.connection.execute(
                    "INSERT INTO erosion_states (source_layer, target_layer, time_window, flow, "
                    "stock, state, as_of_merge_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (s.source_layer, s.target_layer, s.window, s.flow, s.stock, s.state,
                     self._merge_id(s.as_of)),
                )  # fmt: skip

    def erosion_states(self) -> list[ErosionState]:
        rows = self.connection.execute(
            "SELECT e.source_layer, e.target_layer, e.time_window, e.flow, e.stock, e.state, "
            "m.integration_commit_sha FROM erosion_states e JOIN merge_records m "
            "ON e.as_of_merge_id = m.id ORDER BY e.source_layer, e.target_layer, e.time_window"
        ).fetchall()
        return [ErosionState(*row) for row in rows]

    # Runs and reports ------------------------------------------------------------------------

    def save_training_run(self, run: object, manifest: dict | None) -> None:
        produced = None
        version = getattr(run, "model_version", None)
        if version is not None:
            row = self.connection.execute(
                "SELECT id FROM risk_models WHERE version=?", (version,)
            ).fetchone()
            produced = row[0] if row else None
        status = run.status  # type: ignore[attr-defined]
        reason = run.reason  # type: ignore[attr-defined]
        details = dict(manifest or {})
        if reason is not None and status != "failed":
            details["reason"] = reason
        model_type = run.model_type.replace("-", "_")  # type: ignore[attr-defined]
        with self.connection:
            self.connection.execute(
                "INSERT OR REPLACE INTO training_runs (id, status, trigger_type, started_at, "
                "finished_at, model_type, training_changes, positives, manifest, failure_reason, "
                "produced_model_id) VALUES (?, ?, 'cli', ?, ?, ?, ?, ?, ?, ?, ?)",
                (run.id, status, run.started_at.isoformat(),  # type: ignore[attr-defined]
                 None if status == "running" else _now(), model_type,
                 run.training_changes, run.positives,  # type: ignore[attr-defined]
                 json.dumps(details, sort_keys=True) if details else None,
                 reason if status == "failed" else None, produced),
            )  # fmt: skip

    def save_report(self, report: ReportRecord) -> str:
        rid = _id()
        with self.connection:  # the report and its violations in one transaction (SDD 3.5.5)
            self.connection.execute(
                "INSERT INTO reports (id, branch, base_sha, head_sha, model_version, "
                "risk_probability, risk_band, top_contributions, change_impact, cdi_value, "
                "cdi_mode, cdi_provisional, cdi_deltas, quality_category, reviewers, summary, "
                "config_errors, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?, ?)",
                (rid, report.branch, report.base_sha, report.head_sha, report.model_version,
                 report.risk_probability, report.risk_band, json.dumps(report.top_contributions),
                 json.dumps(report.change_impact, sort_keys=True), report.cdi_value,
                 report.cdi_mode,
                 None if report.cdi_provisional is None else int(report.cdi_provisional),
                 None if report.cdi_deltas is None else json.dumps(report.cdi_deltas,
                                                                   sort_keys=True),
                 report.quality_category, json.dumps(report.reviewers),
                 json.dumps(report.summary, sort_keys=True),
                 None if report.config_errors is None else json.dumps(report.config_errors),
                 _now()),
            )  # fmt: skip
            for v in report.violations:
                self.connection.execute(
                    "INSERT INTO report_violations (id, report_id, rule_id, severity, "
                    "source_file, line, target_file, message, suggested_fix) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        _id(),
                        rid,
                        *(_text(x) if isinstance(x, str) else x for x in asdict(v).values()),
                    ),
                )
        return rid


def open_storage(
    common_dir: Path, model_dir: Path | None
) -> tuple[SqliteResultStore, ModelFileStore]:
    """``.git/mergesentinel/`` (results.db and models/), or ``model_dir`` for both (D-197)."""
    root = Path(model_dir) if model_dir is not None else Path(common_dir) / "mergesentinel"
    results = SqliteResultStore(root / "results.db")
    return results, ModelFileStore(root, results)
