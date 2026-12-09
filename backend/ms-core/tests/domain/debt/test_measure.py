"""Raw CDI deltas: Lizard complexity, jscpd duplication, fan-out coupling (D-105, D-112)."""

from pathlib import Path

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.architecture.analyzer import ArchitectureAnalyzer
from ms_core.domain.debt import measure
from ms_core.domain.debt.measure import duplication_share, file_complexity, measure_deltas
from tests.conftest import GitRepo

PY = (
    b"def a(x):\n    if x:\n        return 1\n"
    b"    for i in range(3):\n        x += i\n    return x\n"
)
TS = b"export const f = (a: number) => a > 1 ? 2 : 3;\n"
BIG = "".join(f"def f{i}(a, b):\n    c = a * {i} + b\n    return c - {i}\n\n" for i in range(12))


def deltas(repo: GitRepo, base: str, head: str):
    git = GitCliAdapter(repo.path)
    analyzer = ArchitectureAnalyzer()
    return measure_deltas(
        git, base, head, git.changed_files(base, head),
        analyzer.build_graph(git, base), analyzer.build_graph(git, head),
    )  # fmt: skip


def test_file_complexity_python_and_ts() -> None:
    assert file_complexity("a.py", PY) == 3
    assert file_complexity("x.ts", TS) == 2
    assert file_complexity("notes.md", PY) == 0


def test_non_utf8_file_contributes_zero() -> None:
    assert file_complexity("a.py", b"def f():\n    return '\xe9'\n") == 0


def test_delta_complexity_head_minus_base(git_repo: GitRepo) -> None:
    base = git_repo.commit({"a.py": "def a():\n    return 1\n"})
    head = git_repo.commit({"a.py": PY.decode(), "b.md": "x\n"})
    assert deltas(git_repo, base, head).complexity == 2.0


def test_delta_coupling_is_fanout_change(git_repo: GitRepo) -> None:
    base = git_repo.commit({"m.py": "import a\n", "a.py": "", "b.py": ""})
    head = git_repo.commit({"m.py": "import a\nimport b\n"})
    assert deltas(git_repo, base, head).coupling == 1.0


def test_renamed_file_measured_on_both_names(git_repo: GitRepo) -> None:
    base = git_repo.commit({"old.py": PY.decode() * 3})
    git_repo.git("mv", "old.py", "new.py")
    head = git_repo.commit({})
    assert deltas(git_repo, base, head).complexity == 0.0


def test_duplication_share_detects_copy() -> None:
    share = duplication_share({"one.py": BIG.encode(), "two.py": BIG.encode()})
    assert share == 0.5  # jscpd counts a duplicated block once: 2 identical files → 50%
    assert duplication_share({"one.py": BIG.encode()}) == 0.0
    assert duplication_share({}) == 0.0


def test_delta_duplication_positive_when_copy_added(git_repo: GitRepo) -> None:
    base = git_repo.commit({"one.py": BIG})
    head = git_repo.commit({"one.py": BIG + "\n# touched\n", "two.py": BIG})
    result = deltas(git_repo, base, head)
    assert result.duplication > 0.0
    assert result.jscpd_failed is False


def test_jscpd_failure_gives_zero_and_counts(
    git_repo: GitRepo, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(measure, "jscpd_binary", lambda: tmp_path / "missing-jscpd")
    base = git_repo.commit({"one.py": BIG})
    head = git_repo.commit({"two.py": BIG})
    result = deltas(git_repo, base, head)
    assert (result.duplication, result.jscpd_failed) == (0.0, True)


def test_file_complexity_is_cached_by_content() -> None:
    measure.complexity_cache_clear()
    assert file_complexity("a.py", PY) == 3
    assert file_complexity("b/c.py", PY) == 3  # same content, other name: same language
    assert measure.complexity_cache_hits() == 1
