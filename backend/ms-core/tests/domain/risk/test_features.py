"""Feature vector schema v2 (Spec 01 §9.1; D-104, D-117, D-240; schema-v2 design)."""

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.architecture.analyzer import ArchitectureAnalyzer
from ms_core.domain.history.features import HistoryIndex
from ms_core.domain.history.units import integration_units
from ms_core.domain.risk.features import (
    FEATURE_NAMES,
    FEATURE_SCHEMA_VERSION,
    V1_FEATURE_NAMES,
    compute_features,
    diffusion,
)
from ms_core.ports.git import ChangedFile
from tests.conftest import GitRepo

FUNC = "def f(x):\n    if x:\n        return 1\n    return 2\n    pass\n    pass\n"


def test_schema_names_and_order() -> None:
    assert FEATURE_SCHEMA_VERSION == "v2"
    assert FEATURE_NAMES == (
        "lines_added", "lines_deleted", "files_touched", "delta_complexity", "delta_coupling",
        "delta_duplication", "change_impact", "new_edges", "author_prior_changes",
        "author_recent_changes", "file_prior_changes", "file_distinct_authors", "file_age_days",
        "subsystems_touched", "directories_touched", "change_entropy",
    )  # fmt: skip
    assert V1_FEATURE_NAMES == FEATURE_NAMES[:13]


def _f(path: str, added: int, deleted: int, status: str = "M", old_path: str | None = None):
    return ChangedFile(path=path, old_path=old_path, added=added, deleted=deleted, status=status)


def test_diffusion_counts_subsystems_and_directories() -> None:
    files = [_f("lib/a.js", 3, 1), _f("lib/router/b.js", 1, 1), _f("test/c.js", 2, 0),
             _f("index.js", 1, 0)]  # fmt: skip
    d = diffusion(files)
    assert d["subsystems_touched"] == 3.0  # lib, test, .
    assert d["directories_touched"] == 4.0  # lib, lib/router, test, .


def test_diffusion_entropy_is_raw_base2() -> None:
    assert diffusion([_f("a.py", 4, 0), _f("b.py", 2, 2)])["change_entropy"] == pytest.approx(1.0)
    four = [_f(f"{n}.py", 1, 1) for n in "abcd"]
    assert diffusion(four)["change_entropy"] == pytest.approx(2.0)
    assert diffusion([_f("a.py", 5, 5)])["change_entropy"] == 0.0


def test_diffusion_zero_changed_lines() -> None:
    d = diffusion([_f("x/a.js", 0, 0), _f("y/b.js", 0, 0)])  # binary or mode-only
    assert d["change_entropy"] == 0.0
    assert d["directories_touched"] == 2.0


def test_diffusion_deleted_and_renamed_paths() -> None:
    d = diffusion([_f("old/x.js", 0, 4, status="D"), _f("b/y.js", 1, 1, "R", old_path="a/y.js")])
    assert d["directories_touched"] == 2.0  # old, b — never a
    assert d["subsystems_touched"] == 2.0


def test_diffusion_no_files() -> None:
    assert diffusion([]) == {
        "subsystems_touched": 0.0, "directories_touched": 0.0, "change_entropy": 0.0,
    }  # fmt: skip


def test_compute_features_on_fixture_change(git_repo: GitRepo) -> None:
    git_repo.commit({"a.py": "import b\n", "b.py": "x = 1\n", "c.py": "y = 2\n"},
                    author="ann <ann@x>", when="2024-01-01T00:00:00+00:00")  # fmt: skip
    base = git_repo.commit({"b.py": "x = 2\n"}, author="ann <ann@x>",
                           when="2024-01-03T00:00:00+00:00")  # fmt: skip
    head = git_repo.commit(
        {"a.py": "import b\nimport c\nimport os\n", "b.py": FUNC, "README.md": "hi\n"},
        author="bob <bob@x>", when="2024-01-05T00:00:00+00:00",
    )  # fmt: skip
    git = GitCliAdapter(git_repo.path)
    analyzer = ArchitectureAnalyzer()
    units = integration_units(git, head)
    vector, deltas = compute_features(
        git, base, head, analyzer.build_graph(git, base), analyzer.build_graph(git, head),
        git.changed_files(base, head), "bob@x", HistoryIndex.build(git, units),
        units[1].merged_at, upto=2,
    )  # fmt: skip
    assert vector.as_dict() == {
        "lines_added": 8.0,
        "lines_deleted": 1.0,
        "files_touched": 2.0,
        "delta_complexity": 2.0,
        "delta_coupling": 1.0,
        "delta_duplication": 0.0,
        "change_impact": 0.0,
        "new_edges": 2.0,
        "author_prior_changes": 0.0,
        "author_recent_changes": 0.0,
        "file_prior_changes": 1.5,
        "file_distinct_authors": 1.0,
        "file_age_days": 1.0,
        "subsystems_touched": 1.0,  # both files at the root: "."
        "directories_touched": 1.0,
        "change_entropy": pytest.approx(0.7642045065086203),  # a.py 2 lines, b.py 7 lines
    }
    assert deltas.jscpd_failed is False


def test_unsupported_files_ignored_in_size(git_repo: GitRepo) -> None:
    base = git_repo.commit({"a.py": "x = 1\n"})
    head = git_repo.commit({"notes.md": "a\nb\nc\n"})
    git = GitCliAdapter(git_repo.path)
    analyzer = ArchitectureAnalyzer()
    units = integration_units(git, head)
    vector, _ = compute_features(
        git, base, head, analyzer.build_graph(git, base), analyzer.build_graph(git, head),
        git.changed_files(base, head), "a@x", HistoryIndex.build(git, units),
        units[0].merged_at, upto=1,
    )  # fmt: skip
    assert vector.as_dict()["lines_added"] == 0.0
    assert vector.as_dict()["files_touched"] == 0.0


def test_renamed_file_keeps_its_history_once(git_repo: GitRepo) -> None:
    body = "".join(f"v{i} = {i}\n" for i in range(30))
    git_repo.commit({"old.py": body}, author="ann <ann@x>", when="2024-01-01T00:00:00+00:00")
    base = git_repo.commit({"old.py": body + "w = 1\n"}, author="ann <ann@x>",
                           when="2024-01-02T00:00:00+00:00")  # fmt: skip
    git_repo.git("mv", "old.py", "new.py")
    head = git_repo.commit({}, author="bob <bob@x>", when="2024-01-03T00:00:00+00:00")
    git = GitCliAdapter(git_repo.path)
    analyzer = ArchitectureAnalyzer()
    units = integration_units(git, head)
    vector, _ = compute_features(
        git, base, head, analyzer.build_graph(git, base), analyzer.build_graph(git, head),
        git.changed_files(base, head), "bob@x", HistoryIndex.build(git, units),
        units[1].merged_at, upto=2,
    )  # fmt: skip
    assert vector.as_dict()["file_prior_changes"] == 2.0


def test_generated_bundles_not_counted(git_repo: GitRepo) -> None:
    base = git_repo.commit({"src/a.js": "export const a = 1;\n"})
    head = git_repo.commit(
        {"dist/app.min.js": "var a=1;\n" * 50, "src/a.js": "export const a = 2;\n"}
    )
    git = GitCliAdapter(git_repo.path)
    analyzer = ArchitectureAnalyzer()
    units = integration_units(git, head)
    vector, _ = compute_features(
        git, base, head, analyzer.build_graph(git, base), analyzer.build_graph(git, head),
        git.changed_files(base, head), "a@x", HistoryIndex.build(git, units),
        units[0].merged_at, upto=1,
    )  # fmt: skip
    assert (vector.as_dict()["files_touched"], vector.as_dict()["lines_added"]) == (1.0, 1.0)
