"""Build the bundled baseline model (design §5.9; D-185, D-242, FR14.4).

Mines flask, requests, express and axios at their pinned snapshots (evaluation/datasets.py),
applies the production split per repository, pools the training parts and the validation parts,
trains once with the fixed settings, and writes ms_core/baseline/. Fails (exit 2) unless the
model is calibrated. Running it twice must leave the four files byte-identical (REL-5).

Run from the repository root: .venv/bin/python -m scripts.build_baseline
"""

import sys
from pathlib import Path

from ms_core.domain.risk.dataset import check_dataset
from ms_core.domain.risk.features import FEATURE_SCHEMA_VERSION
from ms_core.domain.risk.manifest import build_manifest
from ms_core.domain.risk.model import calibration_to_dict, model_version, to_json_bytes
from ms_core.domain.risk.split import production_split
from ms_core.domain.risk.trainer import ModelTrainer

from evaluation.datasets import BASELINE_REPOS, repository_dataset

WINDOW_DAYS = 365
OUT = Path(__file__).resolve().parents[1] / "backend/ms-core/src/ms_core/baseline"


def main() -> int:
    datasets = [repository_dataset(name, WINDOW_DAYS) for name in BASELINE_REPOS]
    train, validation = [], []
    for data in datasets:
        split = production_split(data.rows, data.snapshot, WINDOW_DAYS)
        check_dataset(split.train, split.validation, [])
        train += split.train
        validation += split.validation
        print(
            f"{data.name}: train {len(split.train)} ({sum(r.label for r in split.train)} +), "
            f"validation {len(split.validation)} ({sum(r.label for r in split.validation)} +)"
        )
    trainer = ModelTrainer()
    booster = trainer.train(train, validation)
    calibration = trainer.calibrate(booster, validation)
    if calibration.status != "calibrated":
        print(f"baseline is uncalibrated ({calibration.reason}); nothing written", file=sys.stderr)
        return 2
    booster_json = bytes(booster.save_raw("json"))
    train_pos = sum(r.label for r in train)
    val_pos = sum(r.label for r in validation)
    manifest = build_manifest(
        repositories=[d.section for d in datasets],
        window_days=WINDOW_DAYS,
        t=None,
        positive_rate={"train": round(train_pos / len(train), 6),
                       "validation": round(val_pos / len(validation), 6)},
        counts={"train": len(train), "validation": len(validation)},
    )  # fmt: skip
    manifest["schema_version"] = FEATURE_SCHEMA_VERSION
    manifest["model_version"] = model_version(booster_json, calibration)
    manifest["best_iteration"] = trainer.best_iteration
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "model.json").write_bytes(booster_json)
    (OUT / "calibration.json").write_bytes(to_json_bytes(calibration_to_dict(calibration)))
    (OUT / "importance.json").write_bytes(to_json_bytes(trainer.importance(booster, validation)))
    (OUT / "manifest.json").write_bytes(to_json_bytes(manifest))
    print(
        f"baseline {manifest['model_version']}: A={calibration.a:.4f} B={calibration.b:.4f}, "
        f"{train_pos}/{val_pos} positives, best iteration {trainer.best_iteration}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
