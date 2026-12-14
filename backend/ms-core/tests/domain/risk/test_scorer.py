"""RiskScorer: bands, calibrated probability, top-3 contributions, live parity (Plan 03 Task 4;
D-085, D-117, D-127, D-240)."""

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.adapters.memory_registry import InMemoryModelRegistry
from ms_core.adapters.model_files import ModelFileStore
from ms_core.domain.architecture.analyzer import ArchitectureAnalyzer
from ms_core.domain.risk.dataset import live_features
from ms_core.domain.risk.features import FEATURE_NAMES, FeatureVector
from ms_core.domain.risk.scorer import RiskScorer, risk_band
from tests.conftest import GitRepo

BANDS = (0.30, 0.60, 0.85)


@pytest.mark.parametrize(
    ("p", "band"),
    [(0.0, "low"), (0.2999, "low"), (0.30, "medium"), (0.5999, "medium"), (0.60, "high"),
     (0.8499, "high"), (0.85, "critical"), (1.0, "critical")],
)  # fmt: skip
@pytest.mark.atc("ATC-21")
def test_risk_band_boundaries(p: float, band: str) -> None:
    assert risk_band(p, BANDS) == band


@pytest.mark.atc("ATC-29")
def test_score_with_bundled_baseline(tmp_path) -> None:
    baseline = ModelFileStore(tmp_path, InMemoryModelRegistry()).load_baseline()
    values = dict.fromkeys(FEATURE_NAMES, 0.0) | {
        "lines_added": 400.0,
        "lines_deleted": 50.0,
        "files_touched": 9.0,
        "file_prior_changes": 30.0,
    }
    features = FeatureVector(tuple(values[n] for n in FEATURE_NAMES))
    risk = RiskScorer().score(features, baseline, BANDS, "baseline", retraining_needed=False)
    assert 0.0 < risk.probability < 1.0
    assert risk.band == risk_band(risk.probability, BANDS)
    assert len(risk.contributions) == 3
    magnitudes = [abs(c) for _, _, c in risk.contributions]
    assert magnitudes == sorted(magnitudes, reverse=True)
    for name, value, _ in risk.contributions:
        assert value == values[name]
    assert risk.model_version == baseline.version
    assert risk.schema_version == "v2"
    assert risk.model_kind == "baseline"
    assert risk.trained_at == max(r["snapshot_date"] for r in baseline.manifest["repositories"])
    assert risk.retraining_needed is False
    # The probability is the calibration of the booster margin, whose contributions sum to it.
    margin = RiskScorer().margin(features, baseline)
    assert risk.probability == pytest.approx(baseline.calibration.probability(margin))


def test_features_match_live_features(git_repo: GitRepo) -> None:
    base = git_repo.commit({"a.py": "import b\n", "b.py": "x = 1\n"}, msg="init")
    head = git_repo.commit({"a.py": "import b\nimport c\n", "c.py": "def f():\n    return 1\n"})
    git = GitCliAdapter(git_repo.path)
    analyzer = ArchitectureAnalyzer()
    features, deltas = RiskScorer().features(
        git, base, head, analyzer.build_graph(git, base), analyzer.build_graph(git, head),
        git.changed_files(base, head),
    )  # fmt: skip
    assert features == live_features(git, base, head)
    assert deltas.coupling == 1.0  # a.py gained one edge
