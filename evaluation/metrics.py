"""Evaluation metrics for Chapter 4.2 (D-115). PR-AUC is reported as average precision."""

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


def roc_auc(y: np.ndarray, p: np.ndarray) -> float:
    return float(roc_auc_score(y, p))


def pr_auc(y: np.ndarray, p: np.ndarray) -> float:
    """Average precision (the step-wise area under the precision-recall curve)."""
    return float(average_precision_score(y, p))


def prf(y: np.ndarray, p: np.ndarray, threshold: float) -> tuple[float, float, float]:
    predicted = p >= threshold
    tp = int(np.sum(predicted & (y == 1)))
    fp = int(np.sum(predicted & (y == 0)))
    fn = int(np.sum(~predicted & (y == 1)))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def threshold_max_f1(y: np.ndarray, p: np.ndarray) -> float:
    """The threshold (one of the scores) with the highest F1; ties go to the higher threshold.
    Chosen on the validation window only (D-107)."""
    best_t, best_f1 = 1.0, -1.0
    for t in np.unique(p):
        f1 = prf(y, p, float(t))[2]
        if f1 >= best_f1:
            best_t, best_f1 = float(t), f1
    return best_t


def brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def reliability(y: np.ndarray, p: np.ndarray, bins: int = 10) -> pd.DataFrame:
    """Equal-width bins on [0, 1]; empty bins are left out."""
    index = np.minimum((p * bins).astype(int), bins - 1)
    frame = pd.DataFrame({"bin": index, "p": p, "y": y})
    table = frame.groupby("bin").agg(predicted=("p", "mean"), observed=("y", "mean"),
                                     count=("y", "size"))  # fmt: skip
    return table.reset_index()


def recall_at_effort(
    y: np.ndarray, p: np.ndarray, size: np.ndarray, effort: float = 0.2, density: bool = False
) -> float:
    """Share of positives found when inspecting changes in ranked order until ``effort`` of all
    changed lines is spent. Ranked by probability, or by probability per line (Kamei-style)."""
    score = p / np.maximum(size, 1.0) if density else p
    order = np.argsort(-score, kind="stable")
    spent = np.cumsum(size[order])
    inspected = order[spent <= effort * float(size.sum())]
    positives = int(y.sum())
    return float(y[inspected].sum()) / positives if positives else 0.0
