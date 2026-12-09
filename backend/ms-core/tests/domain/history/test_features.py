"""Author and file history features (Spec 01 §9.1; D-240: only history before the base)."""

from datetime import datetime

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.history.features import HISTORY_FEATURES, HistoryIndex
from ms_core.domain.history.units import integration_units
from tests.conftest import GitRepo


def at(day: int) -> datetime:
    return datetime.fromisoformat(f"2024-01-{day:02d}T00:00:00+00:00")


def index(repo: GitRepo) -> HistoryIndex:
    git = GitCliAdapter(repo.path)
    return HistoryIndex.build(git, integration_units(git, git.resolve("HEAD")))


def history(repo: GitRepo) -> GitRepo:
    repo.commit({"a.py": "1\n"}, author="ann <ann@x>", when=at(1).isoformat())
    repo.commit({"a.py": "2\n", "b.py": "1\n"}, author="bob <bob@x>", when=at(5).isoformat())
    repo.commit({"a.py": "3\n", "c.md": "x\n"}, author="ann <ann@x>", when=at(20).isoformat())
    return repo


def test_feature_names() -> None:
    assert HISTORY_FEATURES == (
        "author_prior_changes",
        "author_recent_changes",
        "file_prior_changes",
        "file_distinct_authors",
        "file_age_days",
    )


def test_author_prior_and_recent_counts(git_repo: GitRepo) -> None:
    idx = index(history(git_repo))
    f = idx.features("ANN@x", ["a.py"], as_of=at(25))
    assert f["author_prior_changes"] == 2.0
    assert f["author_recent_changes"] == 2.0
    late = idx.features(
        "ann@x", ["a.py"], as_of=datetime.fromisoformat("2024-04-05T00:00:00+00:00")
    )
    assert late["author_prior_changes"] == 2.0
    assert late["author_recent_changes"] == 1.0  # only the 2024-01-20 change is within 90 days


def test_file_means_over_touched_files(git_repo: GitRepo) -> None:
    idx = index(history(git_repo))
    f = idx.features("carl@x", ["a.py", "b.py"], as_of=at(25))
    assert f["file_prior_changes"] == (3 + 1) / 2
    assert f["file_distinct_authors"] == (2 + 1) / 2
    assert f["file_age_days"] == (5 + 20) / 2


def test_only_units_up_to_the_base_count(git_repo: GitRepo) -> None:
    idx = index(history(git_repo))
    # Scoring the third unit: its base is the second unit, so units 1-2 count (upto=2).
    f = idx.features("ann@x", ["a.py"], as_of=at(5), upto=2)
    assert f["author_prior_changes"] == 1.0
    assert f["file_prior_changes"] == 2.0
    assert f["file_age_days"] == 0.0


def test_same_second_units_split_by_position_not_time(git_repo: GitRepo) -> None:
    """Rebase merges put several first-parent commits in the same second."""
    same = at(9).isoformat()
    git_repo.commit({"a.py": "1\n"}, author="ann <ann@x>", when=same)
    git_repo.commit({"a.py": "2\n"}, author="ann <ann@x>", when=same)
    git_repo.commit({"a.py": "3\n"}, author="ann <ann@x>", when=same)
    idx = index(git_repo)
    assert idx.features("ann@x", ["a.py"], as_of=at(9), upto=1)["author_prior_changes"] == 1.0
    assert idx.features("ann@x", ["a.py"], as_of=at(9), upto=2)["file_prior_changes"] == 2.0


def test_new_file_has_zero_history(git_repo: GitRepo) -> None:
    idx = index(history(git_repo))
    f = idx.features("ann@x", ["new.py"], as_of=at(25))
    assert (f["file_prior_changes"], f["file_distinct_authors"], f["file_age_days"]) == (0, 0, 0)
    assert idx.features("ann@x", [], as_of=at(25))["file_age_days"] == 0.0


def test_unsupported_files_not_counted(git_repo: GitRepo) -> None:
    idx = index(history(git_repo))
    assert idx.features("x@x", ["c.md"], as_of=at(25))["file_prior_changes"] == 0.0


def test_generated_bundles_not_indexed(git_repo: GitRepo) -> None:
    git_repo.commit({"dist/app.js": "a\n", "src/a.js": "b\n"}, when=at(1).isoformat())
    idx = index(git_repo)
    assert "dist/app.js" not in idx.file_changes
    assert "src/a.js" in idx.file_changes
