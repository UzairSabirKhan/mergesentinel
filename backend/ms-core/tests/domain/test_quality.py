"""PR Quality Category: the worst of three bands (Plan 03 Task 5; D-121, FR12.17; spec §5)."""

import pytest

from ms_core.domain.policy.violation import Violation
from ms_core.domain.quality import classify


def v(severity: str) -> Violation:
    return Violation("deny:a->b", "a.py", "b.py", severity, 1, "m", "f")


HISTORY = [float(i) for i in range(1, 101)]  # median 50.5, 90th percentile 90.1 (linear)


@pytest.mark.parametrize(
    ("risk", "cdi", "history", "violations", "category"),
    [
        # each risk band alone (CDI good, no violations)
        ("low", 10.0, HISTORY, [], "high"),
        ("medium", 10.0, HISTORY, [], "medium"),
        ("high", 10.0, HISTORY, [], "low"),
        ("critical", 10.0, HISTORY, [], "low"),
        # CDI band: at the median → good, at the 90th percentile → fair, above → poor
        ("low", 50.5, HISTORY, [], "high"),
        ("low", 90.1, HISTORY, [], "medium"),
        ("low", 90.2, HISTORY, [], "low"),
        # violation band: none → good, low/medium only → fair, any high/critical → poor
        ("low", 10.0, HISTORY, [v("low"), v("medium")], "medium"),
        ("low", 10.0, HISTORY, [v("medium"), v("critical")], "low"),
        ("low", 10.0, HISTORY, [v("high")], "low"),
        # CDI unavailable, or fewer than 30 merges of history → the CDI band is skipped
        ("low", None, HISTORY, [], "high"),
        ("low", 1e9, [1.0] * 29, [], "high"),
        ("low", 1e9, [1.0] * 30, [], "low"),
        # worst band wins
        ("medium", 90.2, HISTORY, [], "low"),
        ("medium", 10.0, HISTORY, [v("low")], "medium"),
    ],
)
@pytest.mark.atc("ATC-16")
def test_quality_category_decision_table(
    risk: str, cdi: float | None, history: list[float], violations: list, category: str
) -> None:
    assert classify(risk, cdi, history, violations) == category
