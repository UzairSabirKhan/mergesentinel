"""Evaluation metrics (D-115; design §5.10). Pure functions, checked on hand-computable cases."""

import numpy as np
import pytest

from evaluation.metrics import (
    brier,
    pr_auc,
    prf,
    recall_at_effort,
    reliability,
    roc_auc,
    threshold_max_f1,
)


def test_roc_auc_known_values() -> None:
    y = np.array([0, 0, 1, 1])
    assert roc_auc(y, np.array([0.1, 0.2, 0.8, 0.9])) == 1.0
    assert roc_auc(y, np.array([0.9, 0.8, 0.2, 0.1])) == 0.0
    assert roc_auc(y, np.array([0.5, 0.5, 0.5, 0.5])) == 0.5


def test_pr_auc_is_average_precision() -> None:
    y = np.array([1, 0, 1, 0])
    p = np.array([0.9, 0.8, 0.7, 0.1])
    assert pr_auc(y, p) == pytest.approx((1 / 1 + 2 / 3) / 2)


def test_threshold_max_f1_and_prf() -> None:
    y = np.array([0, 0, 0, 1, 1, 1])
    p = np.array([0.1, 0.2, 0.6, 0.4, 0.7, 0.9])
    threshold = threshold_max_f1(y, p)
    assert threshold == pytest.approx(0.4)
    precision, recall, f1 = prf(y, p, threshold)
    assert (precision, recall) == pytest.approx((0.75, 1.0))
    assert f1 == pytest.approx(2 * 0.75 / 1.75)


def test_brier_known() -> None:
    assert brier(np.array([1, 0]), np.array([0.8, 0.4])) == pytest.approx((0.04 + 0.16) / 2)


def test_reliability_bins() -> None:
    y = np.array([0, 1, 0, 1])
    p = np.array([0.05, 0.15, 0.95, 0.91])
    table = reliability(y, p, bins=10)
    assert list(table["count"]) == [1, 1, 2]
    assert list(table["observed"]) == [0.0, 1.0, 0.5]
    assert table["predicted"].iloc[2] == pytest.approx(0.93)


def test_recall_at_effort_orders_by_probability_and_density() -> None:
    y = np.array([1, 0, 1, 0])
    p = np.array([0.9, 0.8, 0.3, 0.1])
    size = np.array([100.0, 10.0, 10.0, 80.0])  # total 200; 20% effort = 40 lines
    # By probability: the first change alone costs 100 > 40, so nothing fits.
    assert recall_at_effort(y, p, size, effort=0.2) == 0.0
    # By risk density (p / size): 0.03 (#3), 0.08 (#2), 0.009 (#1), 0.00125 (#4) →
    # #2 then #3 fit in 20 lines: one of two positives found.
    assert recall_at_effort(y, p, size, effort=0.2, density=True) == 0.5


def _rows(labels_conf: list[tuple[int, str]]):
    from datetime import datetime, timedelta

    from ms_core.domain.debt.measure import RawDeltas
    from ms_core.domain.risk.dataset import Row
    from ms_core.domain.risk.features import FeatureVector

    start = datetime.fromisoformat("2020-01-01T00:00:00+00:00")
    return [
        Row(
            f"u{i}",
            start + timedelta(days=i),
            FeatureVector((0.0,) * 13),
            label,
            conf,
            RawDeltas(0.0, 0.0, 0.0, False),
        )  # fmt: skip
        for i, (label, conf) in enumerate(labels_conf)
    ]


def test_time_slices_equal_count_in_time_order() -> None:
    from evaluation.evaluate import time_slices

    rows = _rows([(0, "none")] * 10)
    slices = time_slices(rows, 3)
    assert [len(s) for s in slices] == [4, 3, 3]
    assert [r.unit for s in slices for r in s] == [r.unit for r in rows]


def test_high_confidence_keeps_negatives_and_high_positives() -> None:
    from evaluation.evaluate import high_confidence_indices

    rows = _rows([(0, "none"), (1, "low"), (1, "high"), (0, "none")])
    assert high_confidence_indices(rows) == [0, 2, 3]


def test_window_comparison_uses_only_shared_repositories() -> None:
    import pandas as pd

    from evaluation.compare_windows import window_comparison

    def frame(rows: list[tuple[str, str, float]]) -> pd.DataFrame:
        return pd.DataFrame(rows, columns=["repository", "model", "roc_auc"])

    a = frame([("x", "m", 0.6), ("x", "size-only", 0.7), ("y", "m", 0.9), ("y", "size-only", 0.9)])
    b = frame([("x", "m", 0.8), ("x", "size-only", 0.7)])
    out = window_comparison({"365": a, "180": b}, metrics=["roc_auc"])
    assert out.attrs["repositories"] == ["x"]
    assert out.loc["m", "roc_auc 365"] == pytest.approx(0.6)
    assert out.loc["m", "roc_auc 180"] == pytest.approx(0.8)
    assert out.loc["m", "roc_auc 365 minus size-only"] == pytest.approx(-0.1)
    assert out.loc["m", "roc_auc 180 minus size-only"] == pytest.approx(0.1)


def test_dataset_cache_key_changes_with_the_mining_code(tmp_path) -> None:
    # Final review Minor 4 (re-graded): a change to labelling or features must not reuse rows
    # mined by the old code.
    from evaluation.datasets import MINING_SOURCES, sources_digest

    one, two = tmp_path / "a.py", tmp_path / "b.py"
    one.write_text("x = 1\n")
    two.write_text("y = 2\n")
    before = sources_digest([one, two])
    one.write_text("x = 2\n")
    assert sources_digest([one, two]) != before
    names = {p.name for p in MINING_SOURCES}
    assert {"labelling.py", "diff.py", "units.py", "features.py", "git_cli.py"} <= names
    assert all(p.exists() for p in MINING_SOURCES)


def test_adoption_requires_strictly_higher_validation_pr_auc() -> None:
    # Schema-v2 design: v2 is adopted only if the pooled baseline's validation PR-AUC is
    # strictly higher with v2 than with v1 (decided by Uzair before any v2 result was seen).
    from evaluation.compare_schemas import adoption_decision

    assert adoption_decision(v1_pr_auc=0.30, v2_pr_auc=0.31) == "v2"
    assert adoption_decision(v1_pr_auc=0.30, v2_pr_auc=0.30) == "v1"
    assert adoption_decision(v1_pr_auc=0.30, v2_pr_auc=0.29) == "v1"


def test_side_by_side_keeps_xgboost_models_and_differences() -> None:
    import pandas as pd

    from evaluation.compare_schemas import side_by_side

    def frame(v: float) -> pd.DataFrame:
        return pd.DataFrame(
            [("r", "repository-specific", v), ("r", "size-only", 0.7)],
            columns=["repository", "model", "roc_auc"],
        )

    out = side_by_side(frame(0.6), frame(0.65), metrics=["roc_auc"])
    assert list(out["model"]) == ["repository-specific"]
    assert out.loc[0, "roc_auc v2 minus v1"] == pytest.approx(0.05)
