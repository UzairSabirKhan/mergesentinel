"""Score Change Risk (SDD AD-3/SQ-4; D-085, D-117, D-127, D-241).

The booster gives a raw margin and per-feature TreeSHAP contributions on the log-odds scale;
Platt calibration turns the margin into a probability; the probability is mapped to a band with
the boundaries in ms-config.yaml. The three largest contributions by absolute value explain the
model's output. They are not causes of defects, and they are not probability points.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import xgboost as xgb

from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.debt.measure import RawDeltas
from ms_core.domain.risk.dataset import live_features_and_deltas
from ms_core.domain.risk.features import FEATURE_NAMES, FeatureVector
from ms_core.domain.risk.model import RiskModel
from ms_core.ports.git import ChangedFile, GitRepositoryPort

BANDS = ("low", "medium", "high", "critical")


def risk_band(p: float, bands: tuple[float, float, float]) -> str:
    """Low below ``medium``, Medium below ``high``, High below ``critical``, else Critical."""
    medium, high, critical = bands
    if p < medium:
        return "low"
    if p < high:
        return "medium"
    if p < critical:
        return "high"
    return "critical"


@dataclass(frozen=True)
class RiskAssessment:
    probability: float
    band: str
    contributions: tuple[tuple[str, float, float], ...]  # (feature, value, contribution)
    model_version: str
    schema_version: str
    model_kind: str  # "baseline" or "repository-specific"
    trained_at: str | None  # newest data snapshot the model saw (model age, D-087)
    retraining_needed: bool


def _booster(model: RiskModel) -> xgb.Booster:
    booster = xgb.Booster()
    booster.load_model(bytearray(model.booster_json))
    return booster


def _matrix(features: FeatureVector, booster: xgb.Booster) -> xgb.DMatrix:
    names = booster.feature_names or list(FEATURE_NAMES)
    values = features.as_dict()
    row = np.array([[values[name] for name in names]], dtype=np.float64)
    return xgb.DMatrix(row, feature_names=names, nthread=1)


class RiskScorer:
    def features(
        self,
        git: GitRepositoryPort,
        base: str,
        head: str,
        base_graph: DependencyGraph,
        head_graph: DependencyGraph,
        changed: list[ChangedFile],
        author_email: str | None = None,
    ) -> tuple[FeatureVector, RawDeltas]:
        """The live feature path (D-117) with the graphs Check Architecture Policies built."""
        return live_features_and_deltas(
            git, base, head, author_email, base_graph=base_graph, head_graph=head_graph,
            changed=changed,
        )  # fmt: skip

    def margin(self, features: FeatureVector, model: RiskModel) -> float:
        booster = _booster(model)
        return float(booster.predict(_matrix(features, booster), output_margin=True)[0])

    def score(
        self,
        features: FeatureVector,
        model: RiskModel,
        bands: tuple[float, float, float],
        model_kind: str,
        retraining_needed: bool,
    ) -> RiskAssessment:
        booster = _booster(model)
        matrix = _matrix(features, booster)
        margin = float(booster.predict(matrix, output_margin=True)[0])
        contribs = booster.predict(matrix, pred_contribs=True)[0][:-1]  # bias term dropped
        names = booster.feature_names or list(FEATURE_NAMES)
        values = features.as_dict()
        ranked = sorted(zip(names, contribs, strict=True), key=lambda nc: (-abs(nc[1]), nc[0]))
        top = tuple((name, values[name], float(c)) for name, c in ranked[:3])
        probability = model.calibration.probability(margin)
        snapshots = [r.get("snapshot_date") for r in model.manifest.get("repositories", [])]
        dates = [d for d in snapshots if d]
        return RiskAssessment(
            probability=probability,
            band=risk_band(probability, bands),
            contributions=top,
            model_version=model.version,
            schema_version=model.schema_version,
            model_kind=model_kind,
            trained_at=max(dates) if dates else None,
            retraining_needed=retraining_needed,
        )
