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


def test_jscpd_ignores_config_in_the_working_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Final review C1: a repository's own .jscpd.json / package.json "jscpd" key must not steer
    # the measurement (threshold 0 makes jscpd exit 1 on any clone; "semantic" is banned).
    (tmp_path / ".jscpd.json").write_text('{"threshold": 0, "semantic": true}')
    (tmp_path / "package.json").write_text('{"jscpd": {"threshold": 0}}')
    monkeypatch.chdir(tmp_path)
    calls: list[tuple[list[str], object]] = []
    real_run = measure.subprocess.run

    def spy(command, **kwargs):
        calls.append((list(command), kwargs.get("cwd")))
        return real_run(command, **kwargs)

    monkeypatch.setattr(measure.subprocess, "run", spy)
    assert duplication_share({"one.py": BIG.encode(), "two.py": BIG.encode()}) == 0.5
    ((command, cwd),) = calls
    assert command[1:7] == ["--reporters", "json", "--output", command[4], "--silent", "--no-tips"]
    assert len(command) == 8 and not any("semantic" in a or "://" in a for a in command)
    assert cwd is not None and Path(cwd) != tmp_path


def test_unwritable_snapshot_counts_as_jscpd_failure() -> None:
    # A name the file system refuses (too long here; Windows-reserved names elsewhere) must not
    # end the training run: it is a jscpd failure like any other.
    assert duplication_share({"x" * 300 + ".py": BIG.encode()}) is None
