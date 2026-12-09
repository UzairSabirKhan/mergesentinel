"""The bundled baseline ships with the core (FR14.4; D-185, D-241, D-242)."""

from pathlib import Path

import xgboost as xgb

from ms_core.adapters.model_files import ModelFileStore
from ms_core.domain.risk.features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION


def test_bundled_baseline_schema_and_calibration(tmp_path: Path) -> None:
    baseline = ModelFileStore(tmp_path).load_baseline()
    assert baseline.schema_version == FEATURE_SCHEMA_VERSION
    assert baseline.calibration.status == "calibrated"
    assert baseline.calibration.a > 0
    urls = [r["url"] for r in baseline.manifest["repositories"]]
    assert urls == [
        "https://github.com/pallets/flask",
        "https://github.com/psf/requests",
        "https://github.com/expressjs/express",
        "https://github.com/axios/axios",
    ]
    assert not any("httpx" in url for url in urls)
    booster = xgb.Booster()
    booster.load_model(bytearray(baseline.booster_json))
    assert booster.feature_names == list(FEATURE_NAMES)
    assert list(baseline.importance) == sorted(FEATURE_NAMES)
