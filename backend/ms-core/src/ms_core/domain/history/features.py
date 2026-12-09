"""Author and file history features (Spec 01 §9.1; D-240, D-243).

History is cut by position in first-parent order, not by time: a unit's features count the
first ``upto`` units (everything up to and including its base). Rebase merges put several
first-parent commits in the same second, so a time cut-off would leak later units or drop the
base. Time is used only for the 90-day window and file ages, measured from ``as_of`` (the base
commit's committer date). Live scoring builds the index from units up to the base and passes
``upto=None`` (all of them), so training and live scoring count the same units.
"""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ms_core.domain.architecture.imports import language_for
from ms_core.domain.history.units import IntegrationUnit
from ms_core.ports.git import EMPTY_TREE, GitRepositoryPort

HISTORY_FEATURES = (
    "author_prior_changes",
    "author_recent_changes",
    "file_prior_changes",
    "file_distinct_authors",
    "file_age_days",
)
RECENT_DAYS = 90


@dataclass
class HistoryIndex:
    units: int = 0
    # author → [(position, merged_at)]; file → [(position, merged_at, author)], position-sorted.
    author_changes: dict[str, list[tuple[int, datetime]]] = field(default_factory=dict)
    file_changes: dict[str, list[tuple[int, datetime, str]]] = field(default_factory=dict)

    @classmethod
    def build(cls, git: GitRepositoryPort, units: list[IntegrationUnit]) -> HistoryIndex:
        authors: dict[str, list[tuple[int, datetime]]] = defaultdict(list)
        files: dict[str, list[tuple[int, datetime, str]]] = defaultdict(list)
        for position, unit in enumerate(units):
            author = unit.author_email.lower()
            authors[author].append((position, unit.merged_at))
            paths: set[str] = set()
            for change in git.changed_files(unit.base or EMPTY_TREE, unit.sha):
                for path in (change.path, change.old_path):
                    if path and language_for(path):
                        paths.add(path)
            for path in sorted(paths):
                files[path].append((position, unit.merged_at, author))
        return cls(len(units), dict(authors), dict(files))

    def features(
        self, author_email: str, touched: list[str], as_of: datetime, upto: int | None = None
    ) -> dict[str, float]:
        limit = self.units if upto is None else upto
        recent_from = as_of - timedelta(days=RECENT_DAYS)
        mine = self.author_changes.get(author_email.lower(), [])
        mine = mine[: bisect_left(mine, (limit,))]
        counts: list[float] = []
        distinct: list[float] = []
        ages: list[float] = []
        for path in sorted({p for p in touched if language_for(p)}):
            changes = self.file_changes.get(path, [])
            before = changes[: bisect_left(changes, (limit,))]
            counts.append(float(len(before)))
            distinct.append(float(len({author for _, _, author in before})))
            if before:
                last = max(when for _, when, _ in before)
                ages.append(max(0.0, (as_of - last).total_seconds() / 86400.0))
            else:
                ages.append(0.0)

        def mean(values: list[float]) -> float:
            return sum(values) / len(values) if values else 0.0

        return {
            "author_prior_changes": float(len(mine)),
            "author_recent_changes": float(sum(1 for _, when in mine if when >= recent_from)),
            "file_prior_changes": mean(counts),
            "file_distinct_authors": mean(distinct),
            "file_age_days": mean(ages),
        }
