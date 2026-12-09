"""Dataset replay, data checks and the mandatory training/live parity test (D-104, D-240)."""

import math
from dataclasses import replace

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.history.units import integration_units
from ms_core.domain.risk.dataset import (
    DataCheckFailed,
    build_dataset,
    check_dataset,
    live_features,
)
from ms_core.domain.risk.features import FeatureVector
from ms_core.domain.risk.labelling import ChangeLabeller, TrainingCancelled
from tests.conftest import GitRepo

BIG = "".join(f"def f{i}(a, b):\n    c = a * {i} + b\n    return c - {i}\n\n" for i in range(12))


def day(n: int) -> str:
    return f"2024-02-{n:02d}T00:00:00+00:00"


def mixed_history(repo: GitRepo) -> GitRepo:
    repo.commit({"pkg/__init__.py": "", "pkg/a.py": "import pkg.b\n", "pkg/b.py": "x = 1\n"},
                msg="init", author="ann <ann@x>", when=day(1))  # fmt: skip
    repo.commit({"pkg/b.py": "def f(x):\n    if x:\n        return 1\n    return 2\n"},
                msg="Add f (#1)", author="bob <bob@x>", when=day(2))  # fmt: skip
    repo.commit({"docs.md": "hello\n"}, msg="Docs (#2)", author="ann <ann@x>", when=day(3))
    repo.commit({"pkg/c.py": BIG}, msg="Add c", author="cy <cy@x>", when=day(4))
    repo.commit({"pkg/b.py": "x = 2\n"}, msg="Bump", author="dependabot[bot] <bot@x>",
                when=day(5))  # fmt: skip
    repo.git("checkout", "-q", "-b", "topic")
    repo.commit({"web/i.ts": "import './u';\n", "web/u.ts": "export const u = 1;\n"},
                author="dee <dee@x>", when=day(6))  # fmt: skip
    repo.commit({"web/u.ts": "export const u = 2;\nexport const v = 3;\n"},
                author="dee <dee@x>", when=day(7))  # fmt: skip
    repo.git("checkout", "-q", "main")
    env = {"GIT_AUTHOR_DATE": day(8), "GIT_COMMITTER_DATE": day(8)}
    repo.git("merge", "-q", "--no-ff", "-m", "Merge pull request #3 from d/topic", "-m",
             "Add web", "topic", env=env)  # fmt: skip
    repo.commit({"pkg/a.py": "import pkg.b\nimport pkg.c\n", "pkg/d.py": BIG},
                msg="Fix crash in a (#4)", author="ann <ann@x>", when=day(9))  # fmt: skip
    for n in range(10, 13):  # three rebase-merged commits in one second
        repo.commit({f"pkg/r{n}.py": f"r = {n}\n"}, author="eve <eve@x>", when=day(12))
    return repo


def dataset(repo: GitRepo, cancelled=lambda: False):
    git = GitCliAdapter(repo.path)
    units = integration_units(git, git.resolve("HEAD"))
    labels, _ = ChangeLabeller().label(git, units, 365, lambda: False)
    return git, units, build_dataset(git, units, labels, cancelled)


def test_training_live_feature_parity(git_repo: GitRepo) -> None:
    git, units, (rows, _) = dataset(mixed_history(git_repo))
    by_sha = {u.sha: u for u in units}
    assert len(rows) >= 7
    for row in rows:
        unit = by_sha[row.unit]
        live = live_features(git, unit.base, unit.sha, author_email=unit.author_email)
        assert live == row.features, f"parity broken for {unit.message_line!r}"


def test_bots_and_unsupported_units_not_rows(git_repo: GitRepo) -> None:
    _, units, (rows, stats) = dataset(mixed_history(git_repo))
    lines = {u.sha: u.message_line for u in units}
    row_lines = {lines[r.unit] for r in rows}
    assert "Docs (#2)" not in row_lines
    assert "Bump" not in row_lines
    assert (stats.bots, stats.no_supported) == (1, 1)
    assert stats.units == len(units)
    assert stats.rows == len(rows)


def test_rows_carry_labels(git_repo: GitRepo) -> None:
    _, units, (rows, _) = dataset(mixed_history(git_repo))
    assert all(r.label in (0, 1) and r.confidence in ("high", "low", "none") for r in rows)
    assert [r.merged_at for r in rows] == sorted(r.merged_at for r in rows)


def test_cancelled_during_replay(git_repo: GitRepo) -> None:
    calls = {"n": 0}

    def cancelled() -> bool:
        calls["n"] += 1
        return calls["n"] > 2

    with pytest.raises(TrainingCancelled):
        dataset(mixed_history(git_repo), cancelled)


def test_check_rejects_nan_and_duplicates(git_repo: GitRepo) -> None:
    _, _, (rows, _) = dataset(mixed_history(git_repo))
    bad = replace(rows[0], features=FeatureVector((math.nan,) + rows[0].features.values[1:]))
    with pytest.raises(DataCheckFailed, match="non-finite"):
        check_dataset([bad, *rows[1:]], [], [])
    with pytest.raises(DataCheckFailed, match="duplicate"):
        check_dataset(rows + rows[:1], [], [])


def test_check_rejects_overlapping_or_unordered_splits(git_repo: GitRepo) -> None:
    _, _, (rows, _) = dataset(mixed_history(git_repo))
    with pytest.raises(DataCheckFailed, match="more than one split"):
        check_dataset(rows[:4], rows[3:], [])
    with pytest.raises(DataCheckFailed, match="order"):
        check_dataset(rows[4:], rows[:4], [])
    check_dataset(rows[:4], rows[4:6], rows[6:])
