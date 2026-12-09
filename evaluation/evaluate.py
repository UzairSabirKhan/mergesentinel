"""D-115 core evaluation for Chapter 4.2 (design §5.10, §8).

Per evaluation repository: the repository-specific model (evaluation split), the generic model
trained leave-one-repository-out (D-110), size-only and majority-class baselines. Thresholds are
chosen on validation only (max F1, D-107). A repository failing 30/10 in its evaluation split,
or with fewer than 10 test positives, is left out of the average and reported with its reason.
Every number written here comes from this run; nothing is typed by hand.

Run from the repository root: .venv/bin/python -m evaluation.evaluate
"""

import sys
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import xgboost as xgb  # noqa: E402
from ms_core.domain.risk.dataset import Row  # noqa: E402
from ms_core.domain.risk.features import FEATURE_NAMES  # noqa: E402
from ms_core.domain.risk.model import Calibration  # noqa: E402
from ms_core.domain.risk.split import evaluation_split, production_split  # noqa: E402
from ms_core.domain.risk.trainer import InsufficientHistory, ModelTrainer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

from evaluation.datasets import BASELINE_REPOS, RepoData, repository_dataset  # noqa: E402
from evaluation.metrics import (  # noqa: E402
    brier,
    pr_auc,
    prf,
    reliability,
    roc_auc,
    threshold_max_f1,
)

WINDOW_DAYS = 365
MIN_TEST_POSITIVES = 10
OUT = Path(__file__).resolve().parent / "outputs" / "eval"
_SIZE = (FEATURE_NAMES.index("lines_added"), FEATURE_NAMES.index("lines_deleted"))


@dataclass
class Scored:
    validation: np.ndarray
    test: np.ndarray


def _xy(rows: list[Row]) -> tuple[np.ndarray, np.ndarray]:
    x = np.array([r.features.values for r in rows], dtype=np.float64).reshape(
        -1, len(FEATURE_NAMES)
    )
    return x, np.array([r.label for r in rows], dtype=np.int64)


def _probabilities(booster: xgb.Booster, calibration: Calibration, rows: list[Row]) -> np.ndarray:
    x, _ = _xy(rows)
    margins = booster.predict(xgb.DMatrix(x, feature_names=list(FEATURE_NAMES), nthread=1),
                              output_margin=True)  # fmt: skip
    return np.array([calibration.probability(float(m)) for m in margins])


def _xgb_model(
    train: list[Row], validation: list[Row], test: list[Row]
) -> tuple[Scored, Calibration]:
    trainer = ModelTrainer()
    booster = trainer.train(train, validation)
    calibration = trainer.calibrate(booster, validation)
    return Scored(_probabilities(booster, calibration, validation),
                  _probabilities(booster, calibration, test)), calibration  # fmt: skip


def _size_only(train: list[Row], validation: list[Row], test: list[Row]) -> Scored:
    def size(rows: list[Row]) -> np.ndarray:
        x, _ = _xy(rows)
        return np.log1p(x[:, _SIZE[0]] + x[:, _SIZE[1]]).reshape(-1, 1)

    _, y = _xy(train)
    model = LogisticRegression().fit(size(train), y)
    return Scored(
        model.predict_proba(size(validation))[:, 1], model.predict_proba(size(test))[:, 1]
    )


def _majority(train: list[Row], validation: list[Row], test: list[Row]) -> Scored:
    prior = float(np.mean(_xy(train)[1]))
    return Scored(np.full(len(validation), prior), np.full(len(test), prior))


def _metrics(repo: str, model: str, scored: Scored, validation: list[Row], test: list[Row]) -> dict:
    _, y_val = _xy(validation)
    _, y_test = _xy(test)
    threshold = threshold_max_f1(y_val, scored.validation)
    precision, recall, f1 = prf(y_test, scored.test, threshold)
    single_score = len(np.unique(scored.test)) == 1
    return {
        "repository": repo, "model": model, "test_rows": len(test),
        "test_positives": int(y_test.sum()), "positive_rate": round(float(y_test.mean()), 4),
        "roc_auc": 0.5 if single_score else round(roc_auc(y_test, scored.test), 4),
        "pr_auc": round(pr_auc(y_test, scored.test), 4),
        "threshold": round(threshold, 4), "precision": round(precision, 4),
        "recall": round(recall, 4), "f1": round(f1, 4),
        "brier": round(brier(y_test, scored.test), 4),
    }  # fmt: skip


def _pooled_production(others: list[RepoData]) -> tuple[list[Row], list[Row]]:
    train, validation = [], []
    for data in others:
        split = production_split(data.rows, data.snapshot, WINDOW_DAYS)
        train += split.train
        validation += split.validation
    return train, validation


def _write_readme(
    frame: pd.DataFrame, averages: pd.DataFrame, excluded: pd.DataFrame, datasets: dict
) -> None:
    """Every number in the README is copied from the CSVs written by this same run."""
    snapshots = "\n".join(
        f"- {name}: {d.section['snapshot_sha']} ({d.section['snapshot_date']})"
        for name, d in datasets.items()
    )
    lines = [
        "# Risk model evaluation (D-115, core table)",
        "",
        f"Window W = {WINDOW_DAYS} days; evaluation split per D-107 (test = last 20% of labelled",
        "rows, training and validation merged by T - W). Thresholds maximise F1 on validation.",
        "PR-AUC is average precision. Generated by `python -m evaluation.evaluate`.",
        "",
        "Snapshots:",
        snapshots,
        "",
        "## Per repository",
        "",
        frame.to_markdown(index=False),
        "",
        "## Averages over repositories",
        "",
        averages.to_markdown(),
        "",
        "## Left out of the averages",
        "",
        excluded.to_markdown(index=False) if len(excluded) else "None.",
        "",
        "Calibration curves: calibration_repository-specific.png, calibration_generic.png.",
    ]
    (OUT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    datasets = {name: repository_dataset(name, WINDOW_DAYS) for name in BASELINE_REPOS}
    results: list[dict] = []
    excluded: list[dict] = []
    curves: list[pd.DataFrame] = []
    for name, data in datasets.items():
        split = evaluation_split(data.rows, data.snapshot, WINDOW_DAYS)
        counts = {
            "repository": name,
            "train_positives": sum(r.label for r in split.train),
            "validation_positives": sum(r.label for r in split.validation),
            "test_positives": sum(r.label for r in split.test),
            "t": split.t.isoformat() if split.t else None,
        }
        if counts["test_positives"] < MIN_TEST_POSITIVES:
            excluded.append({**counts, "reason": f"fewer than {MIN_TEST_POSITIVES} test positives"})
            continue
        try:
            specific, calibration = _xgb_model(split.train, split.validation, split.test)
        except InsufficientHistory as exc:
            excluded.append({**counts, "reason": str(exc)})
            continue
        if calibration.status != "calibrated":
            excluded.append({**counts, "reason": f"uncalibrated ({calibration.reason})"})
            continue
        generic_train, generic_val = _pooled_production(
            [d for n, d in datasets.items() if n != name]
        )
        # One fit; its own validation scores choose its threshold (D-107).
        generic, _ = _xgb_model(generic_train, generic_val, split.test)
        size_only = _size_only(split.train, split.validation, split.test)
        majority = _majority(split.train, split.validation, split.test)
        for model, scored, validation in (
            ("repository-specific", specific, split.validation),
            ("generic (leave-one-out)", generic, generic_val),
            ("size-only", size_only, split.validation),
            ("majority-class", majority, split.validation),
        ):
            results.append(_metrics(name, model, scored, validation, split.test))
        _, y_test = _xy(split.test)
        for model, scored in (
            ("repository-specific", specific),
            ("generic (leave-one-out)", generic),
        ):
            table = reliability(y_test, scored.test)
            table.insert(0, "model", model)
            table.insert(0, "repository", name)
            curves.append(table)
    frame = pd.DataFrame(results)
    frame.to_csv(OUT / "results.csv", index=False)
    pd.DataFrame(excluded).to_csv(OUT / "excluded.csv", index=False)
    averages = (
        frame.groupby("model", sort=False)[["roc_auc", "pr_auc", "f1", "brier"]].mean().round(4)
    )
    averages["repositories"] = frame.groupby("model", sort=False)["repository"].nunique()
    averages.to_csv(OUT / "averages.csv")
    if curves:
        reliability_frame = pd.concat(curves, ignore_index=True)
        reliability_frame.to_csv(OUT / "reliability.csv", index=False)
        for model, group in reliability_frame.groupby("model"):
            fig, ax = plt.subplots(figsize=(4.5, 4.5))
            ax.plot([0, 1], [0, 1], linestyle="--", color="grey", linewidth=1, label="perfect")
            for repo, curve in group.groupby("repository"):
                ax.plot(curve["predicted"], curve["observed"], marker="o", linewidth=1, label=repo)
            ax.set(xlabel="Predicted probability", ylabel="Observed rate", title=model,
                   xlim=(0, 1), ylim=(0, 1))  # fmt: skip
            ax.legend(fontsize=8)
            fig.tight_layout()
            fig.savefig(OUT / f"calibration_{model.split()[0]}.png", dpi=150)
            plt.close(fig)
    _write_readme(frame, averages, pd.DataFrame(excluded), datasets)
    print(frame.to_string(index=False))
    print(averages.to_string())
    if excluded:
        print(pd.DataFrame(excluded).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
