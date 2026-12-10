"""PR Quality Category (D-121, FR12.17): the worst of three bands, with no weights.

- Risk band: Low → good; Medium → fair; High or Critical → poor.
- CDI band: the change's CDI against the repository's recorded Limited-mode CDIs: at most the
  median → good; at most the 90th percentile → fair; above → poor. Skipped when the CDI is
  unavailable or fewer than MIN_HISTORY merges have a CDI.
- Violation band: no new violations → good; only low/medium → fair; any high/critical → poor.

The category is the worst band: good → "high", fair → "medium", poor → "low" (SDD stores
low/medium/high; shown as High / Medium / Low Quality). Coverage is never used (offline).
"""

from __future__ import annotations

import numpy as np

from ms_core.domain.debt.cdi import MIN_HISTORY
from ms_core.domain.policy.violation import Violation

_RANK = {"good": 0, "fair": 1, "poor": 2}
_CATEGORY = {"good": "high", "fair": "medium", "poor": "low"}


def _risk_band(band: str) -> str:
    return {"low": "good", "medium": "fair"}.get(band, "poor")


def _cdi_band(value: float, history: list[float]) -> str:
    values = np.asarray(history, dtype=np.float64)
    if value <= float(np.median(values)):
        return "good"
    if value <= float(np.percentile(values, 90)):
        return "fair"
    return "poor"


def _violation_band(violations: list[Violation]) -> str:
    if not violations:
        return "good"
    if any(v.severity in ("high", "critical") for v in violations):
        return "poor"
    return "fair"


def classify(
    risk_band: str,
    cdi_value: float | None,
    cdi_history: list[float],
    new_violations: list[Violation],
) -> str:
    bands = [_risk_band(risk_band), _violation_band(new_violations)]
    if cdi_value is not None and len(cdi_history) >= MIN_HISTORY:
        bands.append(_cdi_band(cdi_value, cdi_history))
    return _CATEGORY[max(bands, key=_RANK.__getitem__)]
