"""CDI deltas, standardisation and the Limited-mode value (Plan 03 Task 3; D-050, D-112, D-199)."""

import math

import pytest

from ms_core.domain.debt.cdi import (
    LIMITED_WEIGHTS,
    REFERENCE_MERGES,
    SD_FLOORS,
    Z_CLIP,
    CdiCalculator,
    CdiDeltas,
    is_edge_violation,
)
from ms_core.domain.debt.measure import RawDeltas
from ms_core.domain.policy.violation import Violation


def violation(rule_id: str) -> Violation:
    return Violation(rule_id, "a.py", "b.py", "high", 1, "m", "f")


def test_deltas_count_edge_violations_only() -> None:
    new = [
        violation("deny:api->data"),
        violation("deny:api->>data"),
        violation("closed:api"),
        violation("package:api->requests"),
        violation("builtin:cycle"),
        violation("builtin:coupling"),
        violation("custom:no-utils"),
    ]
    d = CdiCalculator().deltas(RawDeltas(3.0, 2.0, 0.01, False), new)
    assert d == CdiDeltas(complexity=3.0, coupling=2.0, duplication=0.01, violations=4.0)
    assert [is_edge_violation(v) for v in new] == [True] * 4 + [False] * 3


def test_parameters_use_oldest_200_and_floors() -> None:
    assert REFERENCE_MERGES == 200
    history = [CdiDeltas(2.0, float(i % 3), 0.05, 0.0) for i in range(200)]
    history += [CdiDeltas(50.0, 9.0, 0.9, 7.0) for _ in range(50)]  # newer merges are ignored
    p = CdiCalculator().parameters_from(history)
    assert p.reference_merges == 200
    assert p.means["complexity"] == pytest.approx(2.0)
    assert p.std_devs["complexity"] == SD_FLOORS["complexity"] == 1.0  # SD 0 → floor
    assert p.std_devs["duplication"] == SD_FLOORS["duplication"] == 0.001
    assert p.std_devs["violations"] == SD_FLOORS["violations"] == 1.0
    coupling = [float(i % 3) for i in range(200)]
    mean = sum(coupling) / 200
    sd = math.sqrt(sum((c - mean) ** 2 for c in coupling) / 200)  # population SD
    assert p.std_devs["coupling"] == pytest.approx(max(sd, 1.0))
    assert p.weights == LIMITED_WEIGHTS
    assert p.provisional is True


def test_parameters_with_fewer_merges_use_all() -> None:
    p = CdiCalculator().parameters_from([CdiDeltas(1.0, 1.0, 0.0, 0.0)] * 8)
    assert p.reference_merges == 8


@pytest.mark.atc("ATC-22")
def test_compute_clips_and_weights() -> None:
    calc = CdiCalculator()
    p = calc.parameters_from([CdiDeltas(0.0, 0.0, 0.0, 0.0)] * 40)  # all SDs at their floors
    record = calc.compute(CdiDeltas(10.0, -1.0, 0.0005, 2.0), p)
    assert record.mode == "limited"
    assert record.provisional is True
    assert record.standardised == {
        "complexity": Z_CLIP,  # 10 SDs above → clipped to 3
        "coupling": -1.0,
        "duplication": pytest.approx(0.5),
        "violations": 2.0,
    }
    expected = sum(LIMITED_WEIGHTS[k] * z for k, z in record.standardised.items())
    assert record.value == pytest.approx(expected)
    assert record.raw == CdiDeltas(10.0, -1.0, 0.0005, 2.0)


def test_weights_sum_to_one() -> None:
    assert sum(LIMITED_WEIGHTS.values()) == pytest.approx(1.0)
    assert LIMITED_WEIGHTS == {
        "complexity": 0.25,
        "coupling": 0.3125,
        "duplication": 0.1875,
        "violations": 0.25,
    }
