"""D-115 core evaluation for Chapter 4.2 (design §5.10, §8).

Per evaluation repository: the repository-specific model (evaluation split), the generic model
trained leave-one-repository-out (D-110), size-only and majority-class baselines. Thresholds are
chosen on validation only (max F1, D-107). A repository failing 30/10 in its evaluation split,
or with fewer than 10 test positives, is left out of the average and reported with its reason.
Every number written here comes from this run; nothing is typed by hand.

Run from the repository root: .venv/bin/python -m evaluation.evaluate
"""

import argparse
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
from ms_core.domain.risk.features import FEATURE_NAMES, V1_FEATURE_NAMES  # noqa: E402
from ms_core.domain.risk.model import Calibration  # noqa: E402
from ms_core.domain.risk.split import evaluation_split, production_split  # noqa: E402
from ms_core.domain.risk.trainer import InsufficientHistory, ModelTrainer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

from evaluation.datasets import BASELINE_REPOS, RepoData, repository_dataset  # noqa: E402
from evaluation.metrics import (  # noqa: E402
    brier,
    pr_auc,
    prf,
    recall_at_effort,
    reliability,
    roc_auc,
    threshold_max_f1,
)

WINDOW_DAYS = 365
MIN_TEST_POSITIVES = 10
OUT = Path(__file__).resolve().parent / "outputs" / "eval"
_SIZE = (FEATURE_NAMES.index("lines_added"), FEATURE_NAMES.index("lines_deleted"))
# The XGBoost models' column set (schema-v2 plan Task 3): v2 is every column, v1 the first 13.
COLUMNS = {"v2": FEATURE_NAMES, "v1": V1_FEATURE_NAMES}


@dataclass
class Scored:
    validation: np.ndarray
    test: np.ndarray


def _xy(rows: list[Row]) -> tuple[np.ndarray, np.ndarray]:
    x = np.array([r.features.values for r in rows], dtype=np.float64).reshape(
        -1, len(FEATURE_NAMES)
    )
    return x, np.array([r.label for r in rows], dtype=np.int64)


def _probabilities(
    booster: xgb.Booster, calibration: Calibration, rows: list[Row], names: tuple[str, ...]
) -> np.ndarray:
    x, _ = _xy(rows)
    x = x[:, [FEATURE_NAMES.index(n) for n in names]]
    margins = booster.predict(xgb.DMatrix(x, feature_names=list(names), nthread=1),
                              output_margin=True)  # fmt: skip
    return np.array([calibration.probability(float(m)) for m in margins])


def _xgb_model(
    train: list[Row], validation: list[Row], test: list[Row], names: tuple[str, ...] = FEATURE_NAMES
) -> tuple[Scored, Calibration]:
    trainer = ModelTrainer(names)
    booster = trainer.train(train, validation)
    calibration = trainer.calibrate(booster, validation)
    names = trainer.feature_names
    return Scored(_probabilities(booster, calibration, validation, names),
                  _probabilities(booster, calibration, test, names)), calibration  # fmt: skip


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


def _pooled_production(
    others: list[RepoData], window: int = WINDOW_DAYS
) -> tuple[list[Row], list[Row]]:
    train, validation = [], []
    for data in others:
        split = production_split(data.rows, data.snapshot, window)
        train += split.train
        validation += split.validation
    return train, validation


def time_slices(rows: list[Row], count: int = 3) -> list[list[Row]]:
    """``count`` consecutive slices of near-equal size, in time order (D-110)."""
    ordered = sorted(rows, key=lambda r: r.merged_at)
    bounds = np.array_split(np.arange(len(ordered)), count)
    return [[ordered[i] for i in part] for part in bounds]


def high_confidence_indices(rows: list[Row]) -> list[int]:
    """Test rows kept for the high-confidence view (D-100): every negative and the positives
    found by both strategies. The model is the same; only low-confidence positives go."""
    return [i for i, r in enumerate(rows) if r.label == 0 or r.confidence == "high"]


def _effort(repo: str, model: str, scored: Scored, test: list[Row]) -> dict:
    x, y = _xy(test)
    size = x[:, _SIZE[0]] + x[:, _SIZE[1]]
    return {
        "repository": repo,
        "model": model,
        "recall_at_20pct_lines_by_probability": round(
            recall_at_effort(y, scored.test, size, 0.2, density=False), 4
        ),
        "recall_at_20pct_lines_by_density": round(
            recall_at_effort(y, scored.test, size, 0.2, density=True), 4
        ),
    }


def _write_readme(
    out: Path, window: int, tables: dict[str, pd.DataFrame], datasets: dict, columns: str
) -> None:
    """Every number in the README is copied from the CSVs written by this same run."""
    snapshots = "\n".join(
        f"- {name}: {d.section['snapshot_sha']} ({d.section['snapshot_date']})"
        for name, d in datasets.items()
    )
    lines = [
        "# Risk model evaluation (D-115)",
        "",
        f"Window W = {window} days; evaluation split per D-107 (test = last 20% of labelled",
        "rows, training and validation merged by T - W). Thresholds maximise F1 on validation.",
        "PR-AUC is average precision. Generated by `python -m evaluation.evaluate`.",
        f"Feature schema for the XGBoost models: {columns} ({len(COLUMNS[columns])} features); "
        "size-only and majority-class do not use it.",
        "",
        "Snapshots:",
        snapshots,
    ]
    titles = {
        "results": "Per repository",
        "averages": "Averages over repositories",
        "excluded": "Left out of the averages",
        "high_confidence": "High-confidence labels only (same models; D-100)",
        "time_slices": "By time slice of the test period (D-110)",
        "effort": "Effort-aware: recall when inspecting 20% of changed lines",
    }
    for key, title in titles.items():
        lines += ["", f"## {title}", ""]
        table = tables.get(key)
        if table is None:
            lines.append("Not run.")
        elif len(table) == 0:
            lines.append("None.")
        else:
            lines.append(table.to_markdown(index=key == "averages"))
    lines += [
        "",
        "## Reading notes",
        "",
        "- Majority-class gives every change the same score: ranked by probability it inspects",
        "  changes in time order; ranked by density (probability per changed line) it inspects",
        "  the smallest changes first.",
        "- High confidence needs both SZZ and a revert within 14 days (D-100); a test set with",
        "  fewer than 10 such positives is not reported.",
        "- Time-slice values rest on the positives shown per slice; slices with fewer than 10",
        "  positives are too small to interpret.",
        "",
        "Calibration curves: calibration_repository-specific.png, calibration_generic.png.",
    ]
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _plot_curves(out: Path, curves: list[pd.DataFrame]) -> None:
    reliability_frame = pd.concat(curves, ignore_index=True)
    reliability_frame.to_csv(out / "reliability.csv", index=False)
    for model, group in reliability_frame.groupby("model"):
        fig, ax = plt.subplots(figsize=(4.5, 4.5))
        ax.plot([0, 1], [0, 1], linestyle="--", color="grey", linewidth=1, label="perfect")
        for repo, curve in group.groupby("repository"):
            ax.plot(curve["predicted"], curve["observed"], marker="o", linewidth=1, label=repo)
        ax.set(xlabel="Predicted probability", ylabel="Observed rate", title=model,
               xlim=(0, 1), ylim=(0, 1))  # fmt: skip
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(out / f"calibration_{model.split()[0]}.png", dpi=150)
        plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window", type=int, default=WINDOW_DAYS)
    parser.add_argument("--columns", choices=sorted(COLUMNS), default="v2")
    parser.add_argument("--extras", nargs="*", default=[],
                        choices=["high-confidence", "time-slices", "effort"])  # fmt: skip
    args = parser.parse_args(argv)
    window = args.window
    out = OUT if window == WINDOW_DAYS else OUT.parent / f"eval-W{window}"
    if args.columns != "v2":
        out = out.parent / f"{out.name}-{args.columns}"
    names = COLUMNS[args.columns]
    out.mkdir(parents=True, exist_ok=True)
    datasets = {name: repository_dataset(name, window) for name in BASELINE_REPOS}
    results, excluded, curves = [], [], []
    high_conf, slices, effort = [], [], []
    for name, data in datasets.items():
        split = evaluation_split(data.rows, data.snapshot, window)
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
            specific, calibration = _xgb_model(split.train, split.validation, split.test, names)
        except InsufficientHistory as exc:
            excluded.append({**counts, "reason": str(exc)})
            continue
        if calibration.status != "calibrated":
            excluded.append({**counts, "reason": f"uncalibrated ({calibration.reason})"})
            continue
        generic_train, generic_val = _pooled_production(
            [d for n, d in datasets.items() if n != name], window
        )
        # One fit per model; its own validation scores choose its threshold (D-107).
        generic, _ = _xgb_model(generic_train, generic_val, split.test, names)
        models = [
            ("repository-specific", specific, split.validation),
            ("generic (leave-one-out)", generic, generic_val),
            ("size-only", _size_only(split.train, split.validation, split.test), split.validation),
            ("majority-class", _majority(split.train, split.validation, split.test),
             split.validation),
        ]  # fmt: skip
        _, y_test = _xy(split.test)
        for model, scored, validation in models:
            results.append(_metrics(name, model, scored, validation, split.test))
            if "effort" in args.extras:
                effort.append(_effort(name, model, scored, split.test))
            if "high-confidence" in args.extras:
                keep = high_confidence_indices(split.test)
                subset = [split.test[i] for i in keep]
                if sum(r.label for r in subset) >= MIN_TEST_POSITIVES:
                    sub = Scored(scored.validation, scored.test[keep])
                    high_conf.append(_metrics(name, model, sub, validation, subset))
                else:
                    note = f"fewer than {MIN_TEST_POSITIVES} positives"
                    positives = sum(r.label for r in subset)
                    high_conf.append(
                        {"repository": name, "model": model, "test_positives": positives,
                         "note": note}
                    )  # fmt: skip
            if "time-slices" in args.extras:
                position = {r.unit: i for i, r in enumerate(split.test)}
                for number, part in enumerate(time_slices(split.test), start=1):
                    idx = [position[r.unit] for r in part]
                    y_part = y_test[idx]
                    row = {"repository": name, "model": model, "slice": number,
                           "rows": len(part), "positives": int(y_part.sum())}  # fmt: skip
                    if 0 < y_part.sum() < len(part) and len(np.unique(scored.test[idx])) > 1:
                        row["roc_auc"] = round(roc_auc(y_part, scored.test[idx]), 4)
                        row["pr_auc"] = round(pr_auc(y_part, scored.test[idx]), 4)
                    slices.append(row)
        for model, scored in (("repository-specific", specific), ("generic", generic)):
            table = reliability(y_test, scored.test)
            table.insert(0, "model", model)
            table.insert(0, "repository", name)
            curves.append(table)
    frame = pd.DataFrame(results)
    by_model = frame.groupby("model", sort=False)
    averages = by_model[["roc_auc", "pr_auc", "f1", "brier"]].mean().round(4)
    averages["repositories"] = by_model["repository"].nunique()
    tables: dict[str, pd.DataFrame] = {
        "results": frame, "averages": averages, "excluded": pd.DataFrame(excluded),
    }  # fmt: skip
    extras = {"high-confidence": ("high_confidence", high_conf),
              "time-slices": ("time_slices", slices), "effort": ("effort", effort)}  # fmt: skip
    for flag, (key, rows) in extras.items():
        if flag in args.extras:
            tables[key] = pd.DataFrame(rows)
    for key, table in tables.items():
        table.to_csv(out / f"{key}.csv", index=key == "averages")
    if curves:
        _plot_curves(out, curves)
    _write_readme(out, window, tables, datasets, args.columns)
    print((out / "README.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
