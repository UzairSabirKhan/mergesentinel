"""Temporal splits (D-107, D-099; design §5.5)."""

from datetime import datetime, timedelta

from ms_core.domain.debt.measure import RawDeltas
from ms_core.domain.risk.dataset import Row
from ms_core.domain.risk.features import FeatureVector
from ms_core.domain.risk.split import evaluation_split, production_split

START = datetime.fromisoformat("2020-01-01T00:00:00+00:00")
ZERO = RawDeltas(0.0, 0.0, 0.0, False)


def rows(n: int, every_days: float = 1.0) -> list[Row]:
    return [
        Row(
            f"u{i:04d}",
            START + timedelta(days=i * every_days),
            FeatureVector((0.0,) * 13),
            i % 7 == 0,
            "low",
            ZERO,
        )  # fmt: skip
        for i in range(n)
    ]


def test_production_split_excludes_last_window() -> None:
    data = rows(1000)
    snapshot = data[-1].merged_at
    s = production_split(data, snapshot, window_days=100)
    used = s.train + s.validation
    assert max(r.merged_at for r in used) <= snapshot - timedelta(days=100)
    assert len(used) == 900
    assert s.test == []
    assert (s.snapshot, s.window_days, s.t) == (snapshot, 100, None)


def test_production_validation_is_last_20_percent() -> None:
    s = production_split(rows(1000), rows(1000)[-1].merged_at, window_days=100)
    assert (len(s.train), len(s.validation)) == (720, 180)
    assert max(r.merged_at for r in s.train) < min(r.merged_at for r in s.validation)


def test_evaluation_split_boundaries() -> None:
    data = rows(1000)
    snapshot = data[-1].merged_at
    s = evaluation_split(data, snapshot, window_days=100)
    assert s.t is not None
    for r in s.train + s.validation:
        assert r.merged_at <= s.t - timedelta(days=100)
    for r in s.test:
        assert s.t < r.merged_at <= snapshot - timedelta(days=100)
    gap = [r for r in data if s.t - timedelta(days=100) < r.merged_at <= s.t]
    assert len(gap) == 100
    assert not {r.unit for r in gap} & {r.unit for r in s.train + s.validation + s.test}


def test_evaluation_test_share() -> None:
    s = evaluation_split(rows(1000), rows(1000)[-1].merged_at, window_days=100)
    assert len(s.test) == 180  # 20% of the 900 labelled rows
    assert len(s.validation) == round(len(s.train + s.validation) * 0.2)


def test_ties_keep_input_order() -> None:
    data = rows(10, every_days=0.0)
    s = production_split(data, data[0].merged_at + timedelta(days=5), window_days=1)
    assert [r.unit for r in s.train + s.validation] == [r.unit for r in data]
