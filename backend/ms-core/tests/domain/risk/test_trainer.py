"""ModelTrainer: SMOTE on training only, fixed XGBoost settings, Platt with smoothed targets,
importance (D-044, D-085, D-108, D-133, D-181, D-242, D-253; design §5.7)."""

from datetime import datetime, timedelta

import numpy as np
import pytest

from ms_core.domain.debt.measure import RawDeltas
from ms_core.domain.risk.dataset import Row
from ms_core.domain.risk.features import FEATURE_NAMES, FeatureVector
from ms_core.domain.risk.model import TRAINING_PARAMS, Calibration
from ms_core.domain.risk.trainer import (
    InsufficientHistory,
    ModelTrainer,
    fit_platt,
    smote_neighbors,
)

START = datetime.fromisoformat("2020-01-01T00:00:00+00:00")
ZERO = RawDeltas(0.0, 0.0, 0.0, False)


def synthetic(n: int, seed: int, positive_rate: float = 0.15) -> list[Row]:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, len(FEATURE_NAMES)))
    logit = 1.5 * x[:, 0] - 1.0 * x[:, 3] + np.log(positive_rate / (1 - positive_rate))
    y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    return [
        Row(
            f"u{seed}-{i}",
            START + timedelta(hours=i),
            FeatureVector(tuple(map(float, x[i]))),
            int(y[i]),
            "low",
            ZERO,
        )  # fmt: skip
        for i in range(n)
    ]


def test_training_params_are_the_fixed_settings() -> None:
    assert TRAINING_PARAMS == {
        "objective": "binary:logistic", "eval_metric": "logloss", "booster": "gbtree",
        "tree_method": "hist", "max_depth": 4, "eta": 0.05, "min_child_weight": 5,
        "subsample": 0.8, "colsample_bytree": 0.8, "lambda": 1.0, "seed": 42, "nthread": 1,
    }  # fmt: skip


def test_insufficient_positives_raises_before_smote() -> None:
    train = [r for r in synthetic(2000, 1) if r.label == 0][:500]
    positives = [r for r in synthetic(2000, 1) if r.label == 1][:29]
    with pytest.raises(InsufficientHistory) as exc:
        ModelTrainer().train(train + positives, synthetic(400, 2))
    assert (exc.value.train_positives, exc.value.validation_positives)[0] == 29


@pytest.mark.parametrize(("positives", "k"), [(2, 1), (3, 2), (6, 5), (30, 5)])
def test_smote_k_neighbors_guard(positives: int, k: int) -> None:
    assert smote_neighbors(positives) == k


def test_train_is_deterministic() -> None:
    train, val = synthetic(1500, 3), synthetic(500, 4)
    one = ModelTrainer().train(train, val).save_raw("json")
    two = ModelTrainer().train(train, val).save_raw("json")
    assert bytes(one) == bytes(two)


def test_booster_truncated_to_best_iteration() -> None:
    trainer = ModelTrainer()
    booster = trainer.train(synthetic(1500, 5), synthetic(500, 6))
    assert trainer.best_iteration is not None
    assert booster.num_boosted_rounds() == trainer.best_iteration + 1
    assert booster.num_boosted_rounds() < 1000


def test_platt_recovers_known_slope() -> None:
    rng = np.random.default_rng(7)
    m = rng.normal(scale=1.5, size=5000)
    y = (rng.random(5000) < 1 / (1 + np.exp(-(2.0 * m - 1.0)))).astype(int)
    cal = fit_platt(m, y)
    assert cal.status == "calibrated"
    assert abs(cal.a - 2.0) < 0.2
    assert abs(cal.b + 1.0) < 0.2


def test_platt_uses_smoothed_targets() -> None:
    m = np.concatenate([np.linspace(1, 3, 20), np.linspace(-3, -1, 80)])
    y = np.concatenate([np.ones(20, dtype=int), np.zeros(80, dtype=int)])
    cal = fit_platt(m, y)
    assert np.isfinite(cal.a) and np.isfinite(cal.b)
    assert cal.status == "calibrated"
    # Without smoothing, perfectly separable data drives A to infinity (no convergence).
    assert 0 < cal.a < 50


def test_uncalibrated_when_slope_not_positive() -> None:
    rng = np.random.default_rng(8)
    m = rng.normal(size=2000)
    y = (rng.random(2000) < 1 / (1 + np.exp(2.0 * m))).astype(int)
    cal = fit_platt(m, y)
    assert (cal.status, cal.reason) == ("uncalibrated", "slope A <= 0")


@pytest.mark.atc("ATC-34")
def test_uncalibrated_when_few_validation_positives() -> None:
    m = np.linspace(-2, 2, 200)
    y = np.zeros(200, dtype=int)
    y[-9:] = 1
    assert fit_platt(m, y).reason == "too few validation positives"


def test_calibration_probability() -> None:
    cal = Calibration(a=2.0, b=-1.0, n=10, positives=5, status="calibrated", reason=None)
    assert cal.probability(0.5) == pytest.approx(0.5)


@pytest.mark.atc("ATC-35")
def test_importance_has_every_feature_and_no_bias() -> None:
    trainer = ModelTrainer()
    val = synthetic(500, 10)
    booster = trainer.train(synthetic(1500, 9), val)
    importance = trainer.importance(booster, val)
    assert list(importance) == list(FEATURE_NAMES)
    assert all(v >= 0 for v in importance.values())
    assert max(importance, key=importance.get) in ("lines_added", "delta_complexity")


def test_calibrate_uses_validation_margins() -> None:
    trainer = ModelTrainer()
    val = synthetic(600, 12)
    cal = trainer.calibrate(trainer.train(synthetic(1500, 11), val), val)
    assert cal.n == 600
    assert cal.positives == sum(r.label for r in val)
    assert cal.status == "calibrated" and cal.a > 0


def test_trainer_on_v1_columns_ignores_the_rest() -> None:
    # Schema-v2 plan Task 2: v1 is the first 13 columns of a v2 row, trained from the same rows.
    from dataclasses import replace

    import xgboost as xgb

    from ms_core.domain.risk.features import V1_FEATURE_NAMES

    train, validation = synthetic(600, 1), synthetic(300, 2)
    trainer = ModelTrainer(V1_FEATURE_NAMES)
    booster = trainer.train(train, validation)
    assert booster.feature_names == list(V1_FEATURE_NAMES)
    assert list(trainer.importance(booster, validation)) == list(V1_FEATURE_NAMES)
    shifted = [
        replace(r, features=FeatureVector(r.features.values[:13] + (99.0, -7.0, 3.5)))
        for r in validation
    ]
    assert trainer.calibrate(booster, shifted) == trainer.calibrate(booster, validation)
    x = np.array([r.features.values[:13] for r in validation])
    direct = booster.predict(xgb.DMatrix(x, feature_names=list(V1_FEATURE_NAMES)))
    assert direct.shape == (300,)


def test_trainer_rejects_unknown_feature_names() -> None:
    with pytest.raises(ValueError, match="unknown feature"):
        ModelTrainer(("x",))


def test_calibration_curve_bins() -> None:
    # Plan 03 Task 2 (D-181, SDD risk_models.calibration_curve): 10 equal-width bins of calibrated
    # probability on validation; empty bins omitted; ascending.
    import xgboost as xgb

    train, validation = synthetic(600, 1), synthetic(300, 2)
    trainer = ModelTrainer()
    booster = trainer.train(train, validation)
    calibration = trainer.calibrate(booster, validation)
    curve = trainer.calibration_curve(booster, validation, calibration)
    x = np.array([r.features.values for r in validation])
    margins = booster.predict(xgb.DMatrix(x, feature_names=list(trainer.feature_names)),
                              output_margin=True)  # fmt: skip
    p = np.array([calibration.probability(float(m)) for m in margins])
    y = np.array([r.label for r in validation])
    assert sum(b["n"] for b in curve) == 300
    assert [b["lower"] for b in curve] == sorted(b["lower"] for b in curve)
    for b in curve:
        upper_ok = (p < b["upper"]) | ((b["upper"] == 1.0) & (p <= 1.0))
        inside = (p >= b["lower"]) & upper_ok
        assert b["n"] == int(inside.sum()) > 0
        assert b["predicted"] == pytest.approx(float(p[inside].mean()))
        assert b["observed"] == pytest.approx(float(y[inside].mean()))
        assert round(b["upper"] - b["lower"], 10) == 0.1
