"""Temporal splits (D-107, D-099; design §5.5).

Only rows merged at or before snapshot − W are labelled (their window is complete). Rows are
ordered by merge time; ties keep their first-parent order. Validation is always the last 20% of
the training pool, so every validation row is later than every training row.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ms_core.domain.risk.dataset import Row

VALIDATION_SHARE = 0.2


@dataclass(frozen=True)
class Splits:
    train: list[Row]
    validation: list[Row]
    test: list[Row] = field(default_factory=list)
    snapshot: datetime | None = None
    window_days: int = 0
    t: datetime | None = None


def _labelled(rows: list[Row], snapshot: datetime, window_days: int) -> list[Row]:
    cutoff = snapshot - timedelta(days=window_days)
    return sorted((r for r in rows if r.merged_at <= cutoff), key=lambda r: r.merged_at)


def _train_validation(pool: list[Row]) -> tuple[list[Row], list[Row]]:
    k = int(len(pool) * (1 - VALIDATION_SHARE))
    return pool[:k], pool[k:]


def production_split(rows: list[Row], snapshot: datetime, window_days: int) -> Splits:
    """Training and validation only (retrain and the bundled baseline)."""
    train, validation = _train_validation(_labelled(rows, snapshot, window_days))
    return Splits(train, validation, [], snapshot, window_days, None)


def evaluation_split(
    rows: list[Row], snapshot: datetime, window_days: int, test_share: float = 0.2
) -> Splits:
    """Train and validate on rows merged by T − W, test on (T, snapshot − W] (D-107)."""
    labelled = _labelled(rows, snapshot, window_days)
    if not labelled:
        return Splits([], [], [], snapshot, window_days, None)
    boundary = max(1, int(len(labelled) * (1 - test_share)))
    t = labelled[boundary - 1].merged_at
    test = [r for r in labelled if r.merged_at > t]
    pool = [r for r in labelled if r.merged_at <= t - timedelta(days=window_days)]
    train, validation = _train_validation(pool)
    return Splits(train, validation, test, snapshot, window_days, t)
