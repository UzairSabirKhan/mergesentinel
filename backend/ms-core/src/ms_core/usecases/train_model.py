"""TrainModel (CD-4b, D-251): mine, label, replay, split, train, calibrate, save, activate.

A failed or cancelled run leaves the active model untouched and saves nothing (FR14.9, D-180,
D-249). An uncalibrated model is saved but never activated (D-242). The rows (with their raw
CDI deltas) are returned so the caller can record merge history (D-263).
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Literal

from ms_core.domain.history.units import integration_units
from ms_core.domain.risk.dataset import Row, build_dataset, check_dataset
from ms_core.domain.risk.features import FEATURE_SCHEMA_VERSION
from ms_core.domain.risk.labelling import ChangeLabeller, TrainingCancelled
from ms_core.domain.risk.manifest import build_manifest, repository_section
from ms_core.domain.risk.model import (
    MIN_TRAIN_POSITIVES,
    MIN_VALIDATION_POSITIVES,
    RiskModel,
    model_version,
)
from ms_core.domain.risk.split import production_split
from ms_core.domain.risk.trainer import InsufficientHistory, ModelTrainer
from ms_core.ports.git import GitRepositoryPort
from ms_core.ports.models import ModelStorePort
from ms_core.ports.results import ResultStorePort
from ms_core.usecases.record_merge import HistoryRecorder, HistorySummary

DEFAULT_WINDOW_DAYS = 365


@dataclass(frozen=True)
class TrainingRun:
    id: str
    trigger: Literal["onboarding", "retrain", "cli"]
    status: Literal["running", "succeeded", "failed"]
    started_at: datetime
    model_type: str = "repository-specific"
    training_changes: int = 0
    positives: int = 0
    reason: str | None = None
    model_version: str | None = None

    @classmethod
    def start(cls, trigger: Literal["onboarding", "retrain", "cli"], now: datetime) -> TrainingRun:
        return cls(f"run-{now:%Y%m%dT%H%M%S}-{trigger}", trigger, "running", now)


@dataclass(frozen=True)
class TrainResult:
    run: TrainingRun
    rows: list[Row] = field(default_factory=list)
    history: HistorySummary | None = None


class TrainModel:
    def __init__(
        self,
        git: GitRepositoryPort,
        store: ModelStorePort,
        window_days: int = DEFAULT_WINDOW_DAYS,
        repository_url: str = "local",
        results: ResultStorePort | None = None,
    ) -> None:
        self._git = git
        self._store = store
        self._window = window_days
        self._url = repository_url
        self._results = results
        self._history: HistorySummary | None = None

    def execute(
        self, run: TrainingRun, cancelled: Callable[[], bool], tip: str = "HEAD"
    ) -> TrainResult:
        started = time.perf_counter()
        self._history = None
        try:
            result = self._train(run, cancelled, tip, started)
        except TrainingCancelled:
            result = TrainResult(replace(run, status="failed", reason="cancelled"))
        except Exception as exc:  # any failure keeps the current model (FR14.9)
            result = TrainResult(
                replace(run, status="failed", reason=str(exc) or type(exc).__name__)
            )
        result = replace(result, history=self._history)
        if self._results is not None:  # every run is recorded (FR14.10)
            manifest = None
            if result.run.model_version is not None:
                manifest = self._store.load(result.run.model_version).manifest
            self._results.save_training_run(result.run, manifest)
        return result

    def _model_in_use(self) -> str:
        """The model scoring changes after this run (SDD training_runs.model_type)."""
        return "repository-specific" if self._store.load_active() is not None else "baseline"

    def _train(
        self, run: TrainingRun, cancelled: Callable[[], bool], tip: str, started: float
    ) -> TrainResult:
        git = self._git
        units = integration_units(git, git.resolve(tip))
        labels, label_stats = ChangeLabeller().label(git, units, self._window, cancelled)
        recorder = HistoryRecorder(git, self._results) if self._results is not None else None
        rows, dataset_stats = build_dataset(
            git, units, labels, cancelled, recorder.on_unit if recorder else None
        )
        if recorder is not None:  # history is kept even if training fails below (spec §9)
            self._history = recorder.finish()
        splits = production_split(rows, units[-1].merged_at, self._window)
        check_dataset(splits.train, splits.validation, [])
        trainer = ModelTrainer()
        try:
            booster = trainer.train(splits.train, splits.validation)
        except InsufficientHistory as exc:
            # Too few positives keeps the baseline: a Succeeded run (FR14.6; Plan 03 spec §10).
            reason = (
                f"baseline kept: {exc.train_positives} training / {exc.validation_positives} "
                f"validation positives (minimum {MIN_TRAIN_POSITIVES} / {MIN_VALIDATION_POSITIVES})"
            )
            return TrainResult(
                replace(
                    run,
                    status="succeeded",
                    model_type=self._model_in_use(),
                    training_changes=len(splits.train) + len(splits.validation),
                    positives=exc.train_positives + exc.validation_positives,
                    reason=reason,
                ),
                rows,
            )
        calibration = trainer.calibrate(booster, splits.validation)
        importance = trainer.importance(booster, splits.validation)
        curve = trainer.calibration_curve(booster, splits.validation, calibration)
        if cancelled():
            raise TrainingCancelled("cancelled before saving")
        booster_json = bytes(booster.save_raw("json"))
        train_pos = sum(r.label for r in splits.train)
        val_pos = sum(r.label for r in splits.validation)
        manifest = build_manifest(
            repositories=[
                repository_section(
                    self._url, units, labels, rows, label_stats.unmapped_lines,
                    label_stats.blamed_lines, dataset_stats.jscpd_failures,
                )
            ],
            window_days=self._window,
            t=None,
            positive_rate={
                "train": round(train_pos / len(splits.train), 6),
                "validation": round(val_pos / len(splits.validation), 6),
            },
            counts={"train": len(splits.train), "validation": len(splits.validation)},
        )  # fmt: skip
        manifest["calibration_curve"] = curve
        model = RiskModel(
            version=model_version(booster_json, calibration),
            schema_version=FEATURE_SCHEMA_VERSION,
            booster_json=booster_json,
            calibration=calibration,
            importance=importance,
            manifest=manifest,
        )
        self._store.save(
            model,
            {"run": run.id, "trigger": run.trigger, "started_at": run.started_at.isoformat(),
             "seconds": round(time.perf_counter() - started, 1)},
        )  # fmt: skip
        reason = None
        if calibration.status == "calibrated":
            self._store.activate(model.version)
        else:
            reason = f"model saved uncalibrated ({calibration.reason}); current model kept"
        return TrainResult(
            replace(
                run,
                status="succeeded",
                model_type=self._model_in_use(),
                training_changes=len(splits.train) + len(splits.validation),
                positives=train_pos + val_pos,
                reason=reason,
                model_version=model.version,
            ),
            rows,
        )
