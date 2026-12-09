"""Author and file history features (Spec 01 §9.1; D-240, D-243).

Every value is "as of" a time (the base commit's committer date): only units merged strictly
before it count, so training replay and live scoring see the same history.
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
    author_times: dict[str, list[datetime]] = field(default_factory=dict)
    file_changes: dict[str, list[tuple[datetime, str]]] = field(default_factory=dict)

    @classmethod
    def build(cls, git: GitRepositoryPort, units: list[IntegrationUnit]) -> HistoryIndex:
        authors: dict[str, list[datetime]] = defaultdict(list)
        files: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
        for unit in units:
            author = unit.author_email.lower()
            authors[author].append(unit.merged_at)
            paths: set[str] = set()
            for change in git.changed_files(unit.base or EMPTY_TREE, unit.sha):
                for path in (change.path, change.old_path):
                    if path and language_for(path):
                        paths.add(path)
            for path in paths:
                files[path].append((unit.merged_at, author))
        return cls(
            {a: sorted(t) for a, t in authors.items()},
            {p: sorted(c) for p, c in files.items()},
        )

    def features(self, author_email: str, touched: list[str], as_of: datetime) -> dict[str, float]:
        times = self.author_times.get(author_email.lower(), [])
        prior = bisect_left(times, as_of)
        recent = prior - bisect_left(times, as_of - timedelta(days=RECENT_DAYS))
        counts: list[float] = []
        distinct: list[float] = []
        ages: list[float] = []
        for path in sorted({p for p in touched if language_for(p)}):
            changes = self.file_changes.get(path, [])
            before = changes[: bisect_left(changes, (as_of, ""))]
            counts.append(float(len(before)))
            distinct.append(float(len({author for _, author in before})))
            ages.append((as_of - before[-1][0]).total_seconds() / 86400.0 if before else 0.0)

        def mean(values: list[float]) -> float:
            return sum(values) / len(values) if values else 0.0

        return {
            "author_prior_changes": float(prior),
            "author_recent_changes": float(recent),
            "file_prior_changes": mean(counts),
            "file_distinct_authors": mean(distinct),
            "file_age_days": mean(ages),
        }
