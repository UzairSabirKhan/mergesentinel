"""ModelTrainer (CD-4b, D-251): SMOTE on training only (D-044), XGBoost with the fixed settings,
early stopping on un-resampled validation, Platt calibration with smoothed targets (D-133,
D-253), and global importance as mean |TreeSHAP| on validation (D-085, D-181)."""

import numpy as np
import xgboost as xgb
from imblearn.over_sampling import SMOTE

from ms_core.domain.risk.dataset import Row
from ms_core.domain.risk.features import FEATURE_NAMES
from ms_core.domain.risk.model import (
    EARLY_STOPPING_ROUNDS,
    MAX_ROUNDS,
    MIN_TRAIN_POSITIVES,
    MIN_VALIDATION_POSITIVES,
    SMOTE_SEED,
    TRAINING_PARAMS,
    Calibration,
)

PLATT_MAX_ITERATIONS = 100
PLATT_TOLERANCE = 1e-5  # absolute gradient, as in Lin, Lin and Weng's Platt algorithm
PLATT_MIN_STEP = 1e-10
_HESSIAN_RIDGE = 1e-12  # numerical safeguard on the Hessian only; the objective is unpenalised


class InsufficientHistory(Exception):
    def __init__(self, train_positives: int, validation_positives: int) -> None:
        super().__init__(
            f"insufficient history: {train_positives} training positives (need "
            f"{MIN_TRAIN_POSITIVES}), {validation_positives} validation positives (need "
            f"{MIN_VALIDATION_POSITIVES})"
        )
        self.train_positives = train_positives
        self.validation_positives = validation_positives


def smote_neighbors(positives: int) -> int:
    return min(5, positives - 1)


def _matrix(rows: list[Row], columns: list[int]) -> tuple[np.ndarray, np.ndarray]:
    x = np.array([r.features.values for r in rows], dtype=np.float64).reshape(
        -1, len(FEATURE_NAMES)
    )
    y = np.array([r.label for r in rows], dtype=np.int64)
    return x[:, columns], y


def _dmatrix(x: np.ndarray, names: tuple[str, ...], y: np.ndarray | None = None) -> xgb.DMatrix:
    return xgb.DMatrix(x, label=y, feature_names=list(names), nthread=1)


def _log_loss(a: float, b: float, m: np.ndarray, t: np.ndarray) -> float:
    z = a * m + b
    # −[t·log σ(z) + (1−t)·log(1−σ(z))] = log(1+e^z) − t·z, computed stably.
    return float(np.sum(np.logaddexp(0.0, z) - t * z))


def fit_platt(margins: np.ndarray, labels: np.ndarray) -> Calibration:
    """Platt scaling with smoothed targets (N₊+1)/(N₊+2) and 1/(N₋+2) (D-253)."""
    m = np.asarray(margins, dtype=np.float64)
    y = np.asarray(labels, dtype=np.int64)
    n_pos = int(y.sum())
    n_neg = int(len(y) - n_pos)

    def result(a: float, b: float, reason: str | None) -> Calibration:
        status = "calibrated" if reason is None else "uncalibrated"
        return Calibration(float(a), float(b), len(y), n_pos, status, reason)

    if n_pos < MIN_VALIDATION_POSITIVES:
        return result(0.0, 0.0, "too few validation positives")
    t = np.where(y == 1, (n_pos + 1) / (n_pos + 2), 1 / (n_neg + 2))
    a, b = 0.0, float(np.log((n_pos + 1) / (n_neg + 1)))
    loss = _log_loss(a, b, m, t)
    converged = False
    for _ in range(PLATT_MAX_ITERATIONS):
        p = 1.0 / (1.0 + np.exp(-(a * m + b)))
        d = p - t
        grad = np.array([np.sum(d * m), np.sum(d)])
        if np.max(np.abs(grad)) < PLATT_TOLERANCE:
            converged = True
            break
        w = p * (1.0 - p)
        hessian = np.array(
            [[np.sum(w * m * m) + _HESSIAN_RIDGE, np.sum(w * m)],
             [np.sum(w * m), np.sum(w) + _HESSIAN_RIDGE]]
        )  # fmt: skip
        try:
            step_a, step_b = np.linalg.solve(hessian, grad)
        except np.linalg.LinAlgError:
            break
        decrease = float(grad @ np.array([step_a, step_b]))  # > 0: Newton step descends
        step = 1.0
        while step >= PLATT_MIN_STEP:  # backtracking with the Armijo condition
            new_a, new_b = a - step * step_a, b - step * step_b
            new_loss = _log_loss(new_a, new_b, m, t)
            if new_loss <= loss - 1e-4 * step * decrease:
                break
            step /= 2.0
        if step < PLATT_MIN_STEP:
            break
        a, b, loss = new_a, new_b, new_loss
    if not converged:
        return result(a, b, "did not converge")
    if a <= 0:
        return result(a, b, "slope A <= 0")
    return result(a, b, None)


class ModelTrainer:
    """Trains on ``feature_names`` (default: the current schema). Rows always carry every
    column of ``FEATURE_NAMES``; a subset such as ``V1_FEATURE_NAMES`` trains the older schema
    from the same rows (schema-v2 plan, Task 2)."""

    def __init__(self, feature_names: tuple[str, ...] = FEATURE_NAMES) -> None:
        unknown = [name for name in feature_names if name not in FEATURE_NAMES]
        if unknown or not feature_names:
            raise ValueError(f"unknown feature names: {unknown}")
        self.feature_names = tuple(n for n in FEATURE_NAMES if n in feature_names)
        self._columns = [FEATURE_NAMES.index(n) for n in self.feature_names]
        self.best_iteration: int | None = None

    def train(self, train_rows: list[Row], validation_rows: list[Row]) -> xgb.Booster:
        x_train, y_train = _matrix(train_rows, self._columns)
        x_val, y_val = _matrix(validation_rows, self._columns)
        train_pos, val_pos = int(y_train.sum()), int(y_val.sum())
        if train_pos < MIN_TRAIN_POSITIVES or val_pos < MIN_VALIDATION_POSITIVES:
            raise InsufficientHistory(train_pos, val_pos)
        smote = SMOTE(k_neighbors=smote_neighbors(train_pos), random_state=SMOTE_SEED)
        x_res, y_res = smote.fit_resample(x_train, y_train)
        booster = xgb.train(
            dict(TRAINING_PARAMS),
            _dmatrix(x_res, self.feature_names, y_res),
            num_boost_round=MAX_ROUNDS,
            evals=[(_dmatrix(x_val, self.feature_names, y_val), "validation")],
            early_stopping_rounds=EARLY_STOPPING_ROUNDS,
            verbose_eval=False,
        )
        self.best_iteration = int(booster.best_iteration)
        return booster[: self.best_iteration + 1]

    def calibrate(self, booster: xgb.Booster, validation_rows: list[Row]) -> Calibration:
        x_val, y_val = _matrix(validation_rows, self._columns)
        margins = booster.predict(_dmatrix(x_val, self.feature_names), output_margin=True)
        return fit_platt(margins, y_val)

    def importance(self, booster: xgb.Booster, validation_rows: list[Row]) -> dict[str, float]:
        x_val, _ = _matrix(validation_rows, self._columns)
        contributions = booster.predict(_dmatrix(x_val, self.feature_names), pred_contribs=True)
        mean_abs = np.abs(contributions[:, : len(self.feature_names)]).mean(axis=0)
        return {name: float(v) for name, v in zip(self.feature_names, mean_abs, strict=True)}

    def calibration_curve(
        self, booster: xgb.Booster, validation_rows: list[Row], calibration: Calibration
    ) -> list[dict]:
        """Predicted against observed bug rate on validation, in 10 equal-width bins of calibrated
        probability; empty bins are omitted (D-181, FR10.6; SDD risk_models.calibration_curve)."""
        x_val, y_val = _matrix(validation_rows, self._columns)
        margins = booster.predict(_dmatrix(x_val, self.feature_names), output_margin=True)
        p = np.array([calibration.probability(float(m)) for m in margins])
        index = np.minimum((p * 10).astype(int), 9)
        curve = []
        for b in range(10):
            inside = index == b
            if inside.any():
                curve.append({
                    "lower": b / 10, "upper": (b + 1) / 10, "n": int(inside.sum()),
                    "predicted": float(p[inside].mean()), "observed": float(y_val[inside].mean()),
                })  # fmt: skip
        return curve
