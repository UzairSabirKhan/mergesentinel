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
