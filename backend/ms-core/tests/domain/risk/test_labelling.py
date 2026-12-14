"""SZZ-inspired and revert-based labelling (D-042, D-043, D-099, D-100)."""

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.history.units import integration_units
from ms_core.domain.risk.diff import nonblank_changed_lines, parse_unified_diff
from ms_core.domain.risk.labelling import ChangeLabeller, TrainingCancelled
from tests.conftest import GitRepo

FUNC = "def f(x):\n    if x:\n        return 1\n    return 2\n"
FIXED = "def f(x):\n    if x is not None:\n        return 1\n    return 0\n"


def day(n: int) -> str:
    return f"2024-01-{n:02d}T00:00:00+00:00"


def build(repo: GitRepo, intro: str = FUNC, fix_day: int = 6) -> dict[str, str]:
    shas = {
        "intro": repo.commit({"f.py": intro}, msg="Add f", when=day(1)),
        "other": repo.commit({"g.py": "y = 1\n"}, msg="Add g", when=day(2)),
        "fix": repo.commit({"f.py": FIXED}, msg="Fix bug in f", when=day(fix_day)),
    }
    return shas


def labels(repo: GitRepo, window: int = 365, drop_first: bool = False):
    git = GitCliAdapter(repo.path)
    units = integration_units(git, git.resolve("HEAD"))
    if drop_first:
        units = units[1:]
    return ChangeLabeller().label(git, units, window, lambda: False)


def test_parse_unified_diff_hunks() -> None:
    text = (
        "diff --git a/old.py b/new.py\nsimilarity index 80%\nrename from old.py\n"
        "rename to new.py\n--- a/old.py\n+++ b/new.py\n@@ -2,2 +2 @@ def f():\n"
        "-    a = 1\n-\n+    a = 2\n@@ -9 +8,0 @@\n-gone\n"
    )
    hunks = parse_unified_diff(text)
    assert [
        (h.path, h.new_path, h.old_start, h.old_len, h.new_start, h.new_len) for h in hunks
    ] == [
        ("old.py", "new.py", 2, 2, 2, 1),
        ("old.py", "new.py", 9, 1, 8, 0),
    ]
    assert hunks[0].removed == ("    a = 1", "")
    assert nonblank_changed_lines(hunks) == 3


@pytest.mark.atc("ATC-30")
def test_szz_blames_introducer(git_repo: GitRepo) -> None:
    shas = build(git_repo)
    result, stats = labels(git_repo)
    assert (result[shas["intro"]].label, result[shas["intro"]].confidence) == (1, "low")
    assert result[shas["intro"]].szz and not result[shas["intro"]].revert
    assert result[shas["other"]].label == 0
    assert result[shas["fix"]].label == 0
    assert stats.fixes == 1
    assert stats.delays_days == [5.0]


@pytest.mark.atc("ATC-32")
def test_introducer_outside_window_not_labelled(git_repo: GitRepo) -> None:
    shas = build(git_repo)
    assert labels(git_repo, window=1)[0][shas["intro"]].label == 0


def test_small_introducer_dropped(git_repo: GitRepo) -> None:
    shas = build(git_repo, intro="def f(x):\n    return x\n")
    git_repo.commit({"f.py": "def f(x):\n    return x + 1\n"}, msg="Fix bug", when=day(7))
    assert labels(git_repo)[0][shas["intro"]].label == 0


def _revert(repo: GitRepo, target: str, when: str) -> str:
    return repo.commit(
        {"g.py": None}, msg=f'Revert "Add g"\n\nThis reverts commit {target}.', when=when
    )


def test_revert_within_14_days(git_repo: GitRepo) -> None:
    shas = build(git_repo)
    _revert(git_repo, shas["other"], day(5))
    result, stats = labels(git_repo)
    assert (result[shas["other"]].label, result[shas["other"]].revert) == (1, True)
    assert stats.reverts == 1
    assert stats.revert_formats == {'Revert "…"': 1}


def test_revert_after_14_days_ignored(git_repo: GitRepo) -> None:
    shas = build(git_repo)
    _revert(git_repo, shas["other"], day(20))
    assert labels(git_repo)[0][shas["other"]].label == 0


@pytest.mark.atc("ATC-31")
def test_both_strategies_high_confidence(git_repo: GitRepo) -> None:
    shas = build(git_repo)
    git_repo.commit(
        {"f.py": FUNC}, msg=f"Undo\n\nThis reverts commit {shas['intro']}.", when=day(8)
    )
    result = labels(git_repo)[0][shas["intro"]]
    assert (result.label, result.confidence, result.szz, result.revert) == (1, "high", True, True)


def test_unmapped_blame_counted(git_repo: GitRepo) -> None:
    build(git_repo)
    _, stats = labels(git_repo, drop_first=True)
    assert stats.unmapped_lines >= 1
    assert stats.blamed_lines >= stats.unmapped_lines


def test_non_supported_files_not_blamed(git_repo: GitRepo) -> None:
    intro = git_repo.commit({"notes.txt": "a\nb\nc\nd\n"}, msg="notes", when=day(1))
    git_repo.commit({"notes.txt": "a\nB\nc\nd\n"}, msg="Fix typo bug", when=day(3))
    result, stats = labels(git_repo)
    assert result[intro].label == 0
    assert stats.blamed_lines == 0


def test_cancelled_stops_labelling(git_repo: GitRepo) -> None:
    build(git_repo)
    git = GitCliAdapter(git_repo.path)
    units = integration_units(git, git.resolve("HEAD"))
    with pytest.raises(TrainingCancelled):
        ChangeLabeller().label(git, units, 365, lambda: True)


def test_generated_bundles_not_blamed(git_repo: GitRepo) -> None:
    bundle = "".join(f"var v{i} = {i};\n" for i in range(8))
    intro = git_repo.commit({"dist/app.js": bundle}, msg="Build", when=day(1))
    git_repo.commit({"dist/app.js": bundle.replace("v3 = 3", "v3 = 4")}, msg="Fix bug",
                    when=day(3))  # fmt: skip
    result, stats = labels(git_repo)
    assert result[intro].label == 0
    assert stats.blamed_lines == 0


def test_parse_unified_diff_paths_with_spaces_and_quoted_names() -> None:
    # Final review I1: git ends a name containing a space with a TAB and C-quotes non-ASCII names.
    text = (
        "diff --git a/my file.py b/my file.py\n--- a/my file.py\t\n+++ b/my file.py\t\n"
        "@@ -1 +1 @@\n-x\n+y\n"
        'diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"\n'
        '--- "a/caf\\303\\251.py"\n+++ "b/caf\\303\\251.py"\n@@ -1 +1 @@\n-x\n+y\n'
    )
    assert [(h.path, h.new_path) for h in parse_unified_diff(text)] == [
        ("my file.py", "my file.py"),
        ("café.py", "café.py"),
    ]


def test_unified_diff_is_independent_of_user_diff_config(git_repo: GitRepo) -> None:
    git_repo.git("config", "diff.noprefix", "true")
    git_repo.git("config", "diff.mnemonicPrefix", "true")
    base = git_repo.commit({"my file.py": "a\nb\n", "café.py": "a\nb\n", "plain.py": "a\nb\n"})
    head = git_repo.commit({"my file.py": "a\nc\n", "café.py": "a\nc\n", "plain.py": "a\nc\n"})
    git = GitCliAdapter(git_repo.path)
    paths = ["café.py", "my file.py", "plain.py"]
    hunks = parse_unified_diff(git.unified_diff(base, head, paths))
    assert sorted((h.path, h.old_start, h.removed) for h in hunks) == [
        ("café.py", 2, ("b",)),
        ("my file.py", 2, ("b",)),
        ("plain.py", 2, ("b",)),
    ]
