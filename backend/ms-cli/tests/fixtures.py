"""Small stand-ins for CLI tests."""

from ms_core.domain.risk.model import Calibration, RiskModel


def stub_model(version: str, schema_version: str = "v2") -> RiskModel:
    """A RiskModel whose booster is never run: enough for storage and registry tests."""
    return RiskModel(
        version=version,
        schema_version=schema_version,
        booster_json=b"{}",
        calibration=Calibration(1.0, 0.0, 100, 20, "calibrated", None),
        importance={"lines_added": 1.0},
        manifest={"schema_version": schema_version, "calibration_curve": []},
    )
