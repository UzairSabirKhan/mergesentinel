"""GitCliAdapter against real throw-away repositories (D-116, D-117, FR16.8, FR16.10, FR16.11)."""

import subprocess
from pathlib import Path

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.ports.git import (
    ChangedFile,
    DefaultBranchUnknown,
    GitCommandError,
    GitRepositoryPort,
)
from tests.conftest import GitRepo, run_git


def test_adapter_satisfies_port(git_repo: GitRepo) -> None:
    assert isinstance(GitCliAdapter(git_repo.path), GitRepositoryPort)


def test_list_and_read_file(git_repo: GitRepo) -> None:
    sha = git_repo.commit({"a/b.py": "x=1\n"})
    git = GitCliAdapter(git_repo.path)
    assert git.list_files(sha) == ["a/b.py"]
    assert git.read_file(sha, "a/b.py") == b"x=1\n"
    assert git.resolve("HEAD") == sha


def test_changed_files_numstat(git_repo: GitRepo) -> None:
    base = git_repo.commit({"m.py": "a = 1\nb = 2\n"})
    head = git_repo.commit({"m.py": "a = 1\nb = 3\n", "n.py": "x = 1\ny = 2\n"})
    changed = GitCliAdapter(git_repo.path).changed_files(base, head)
    assert changed == [
        ChangedFile(path="m.py", old_path=None, added=1, deleted=1, status="M"),
        ChangedFile(path="n.py", old_path=None, added=2, deleted=0, status="A"),
    ]


def test_changed_files_rename_delete_and_binary(git_repo: GitRepo) -> None:
    body = "".join(f"line {i}\n" for i in range(20))
    base = git_repo.commit({"old.py": body, "gone.py": "z = 1\n"})
    (git_repo.path / "img.bin").write_bytes(b"\x00\x01\x02")
    git_repo.git("add", "img.bin")
    git_repo.git("mv", "old.py", "new.py")
    head = git_repo.commit({"gone.py": None})
    changed = {c.path: c for c in GitCliAdapter(git_repo.path).changed_files(base, head)}
    assert changed["new.py"].status == "R"
    assert changed["new.py"].old_path == "old.py"
    assert changed["gone.py"].status == "D"
    assert (changed["img.bin"].added, changed["img.bin"].deleted) == (0, 0)


def test_merge_base(git_repo: GitRepo) -> None:
    root = git_repo.commit({"a.py": "1\n"})
    git_repo.git("checkout", "-q", "-b", "feature")
    feature = git_repo.commit({"b.py": "2\n"})
    git_repo.git("checkout", "-q", "main")
    main = git_repo.commit({"c.py": "3\n"})
    assert GitCliAdapter(git_repo.path).merge_base(main, feature) == root


def test_is_shallow_false_then_true(git_repo: GitRepo, tmp_path: Path) -> None:
    git_repo.commit({"a.py": "1\n"})
    git_repo.commit({"a.py": "2\n"})
    assert GitCliAdapter(git_repo.path).is_shallow() is False
    clone = tmp_path / "shallow"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", f"file://{git_repo.path}", str(clone)],
        check=True,
        capture_output=True,
    )
    assert GitCliAdapter(clone).is_shallow() is True


def test_default_branch_from_origin_head(git_repo: GitRepo, tmp_path: Path) -> None:
    git_repo.commit({"a.py": "1\n"})
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", str(git_repo.path), str(clone)], check=True, capture_output=True
    )
    assert GitCliAdapter(clone).default_branch() == "origin/main"


def test_default_branch_unknown_raises(git_repo: GitRepo) -> None:
    git_repo.commit({"a.py": "1\n"})
    with pytest.raises(DefaultBranchUnknown):
        GitCliAdapter(git_repo.path).default_branch()


def test_has_uncommitted_changes(git_repo: GitRepo) -> None:
    git_repo.commit({"a.py": "1\n"})
    git = GitCliAdapter(git_repo.path)
    assert git.has_uncommitted_changes() is False
    (git_repo.path / "a.py").write_text("2\n")
    assert git.has_uncommitted_changes() is True


def test_untracked_files_are_not_uncommitted_changes(git_repo: GitRepo) -> None:
    git_repo.commit({"a.py": "1\n"})
    git = GitCliAdapter(git_repo.path)
    (git_repo.path / "run.log").write_text("log\n")
    assert git.has_uncommitted_changes() is False
    git_repo.git("add", "run.log")
    assert git.has_uncommitted_changes() is True


def test_first_parent_commits_order(git_repo: GitRepo) -> None:
    c1 = git_repo.commit({"a.py": "1\n"}, msg="one", when="2024-01-01T00:00:00+00:00")
    git_repo.git("checkout", "-q", "-b", "side")
    side = git_repo.commit({"s.py": "s\n"}, msg="side", when="2024-01-02T00:00:00+00:00")
    git_repo.git("checkout", "-q", "main")
    c2 = git_repo.commit({"b.py": "2\n"}, msg="two", when="2024-01-03T00:00:00+00:00")
    run_git(
        git_repo.path,
        "merge",
        "-q",
        "--no-ff",
        "-m",
        "merge side",
        "side",
        env={
            "GIT_AUTHOR_DATE": "2024-01-04T00:00:00+00:00",
            "GIT_COMMITTER_DATE": "2024-01-04T00:00:00+00:00",
        },
    )
    merge = git_repo.git("rev-parse", "HEAD")
    commits = GitCliAdapter(git_repo.path).first_parent_commits(None, merge)
    assert [c.sha for c in commits] == [c1, c2, merge]
    assert side not in {c.sha for c in commits}
    assert commits[-1].parents == (c2, side)
    assert commits[0].author_name == "a"
    assert commits[0].message == "one"
    assert commits[0].authored_at.isoformat() == "2024-01-01T00:00:00+00:00"
    since = GitCliAdapter(git_repo.path).first_parent_commits(c1, merge)
    assert [c.sha for c in since] == [c2, merge]


def test_read_files_batch_equals_read_file(git_repo: GitRepo) -> None:
    files: dict[str, str | None] = {f"pkg/m{i}.py": f"v = {i}\n" for i in range(99)}
    files["a b/é.py"] = "unicode = True\n"
    sha = git_repo.commit(files)
    git = GitCliAdapter(git_repo.path)
    paths = git.list_files(sha)
    assert "a b/é.py" in paths
    assert len(paths) == 100
    batch = git.read_files(sha, paths)
    assert batch == {p: git.read_file(sha, p) for p in paths}


# --- final-review regressions ------------------------------------------------------------------


def test_list_files_skips_submodules_and_symlinks(git_repo: GitRepo) -> None:
    sha = git_repo.commit({"a.py": "x = 1\n"})
    git_repo.git("update-index", "--add", "--cacheinfo", f"160000,{sha},vendor/chart.js")
    (git_repo.path / "link.py").symlink_to("a.py")
    git_repo.git("add", "link.py")
    head = git_repo.commit({})
    assert GitCliAdapter(git_repo.path).list_files(head) == ["a.py"]


def test_status_does_not_write_the_index(git_repo: GitRepo) -> None:
    import os

    git_repo.commit({"a.py": "1\n"})
    target = git_repo.path / "a.py"
    os.utime(target, ns=(10**18, 10**18))  # stat data now differs from the index
    index = git_repo.path / ".git" / "index"
    before = index.stat().st_mtime_ns
    assert GitCliAdapter(git_repo.path).has_uncommitted_changes() is False
    assert index.stat().st_mtime_ns == before


def test_non_utf8_path_names_do_not_crash(git_repo: GitRepo) -> None:
    import os

    base = git_repo.commit({"a.py": "1\n"})
    os.chdir(git_repo.path)
    with open(b"caf\xe9.py", "wb") as handle:
        handle.write(b"import a\n")
    git_repo.git("add", "-A")
    head = git_repo.commit({})
    git = GitCliAdapter(git_repo.path)
    names = git.list_files(head)
    assert len(names) == 2
    odd = next(n for n in names if n != "a.py")
    assert git.read_files(head, [odd])[odd] == b"import a\n"
    assert {c.path for c in git.changed_files(base, head)} == {odd}


def test_partial_clone_never_fetches(git_repo: GitRepo, tmp_path: Path) -> None:
    git_repo.git("config", "uploadpack.allowFilter", "true")
    sha = git_repo.commit({"a.py": "x = 1\n"})
    clone = tmp_path / "partial"
    subprocess.run(
        ["git", "clone", "-q", "--no-checkout", "--filter=blob:none",
         f"file://{git_repo.path}", str(clone)],
        check=True, capture_output=True,
    )  # fmt: skip
    objects = sorted(p.name for p in (clone / ".git" / "objects" / "pack").iterdir())
    with pytest.raises(GitCommandError):
        GitCliAdapter(clone).read_files(sha, ["a.py"])
    assert sorted(p.name for p in (clone / ".git" / "objects" / "pack").iterdir()) == objects


# --- Plan 02 Task 1: training reads ---------------------------------------------------------


def test_commit_info_has_committer_date(git_repo: GitRepo) -> None:
    sha = git_repo.commit(
        {"a.py": "1\n"}, when="2024-01-01T00:00:00+00:00", committed="2024-02-01T00:00:00+00:00"
    )
    (info,) = GitCliAdapter(git_repo.path).first_parent_commits(None, sha)
    assert info.authored_at.isoformat() == "2024-01-01T00:00:00+00:00"
    assert info.committed_at.isoformat() == "2024-02-01T00:00:00+00:00"


def test_commits_in_range_of_merge(git_repo: GitRepo) -> None:
    git_repo.commit({"a.py": "1\n"}, when="2024-01-01T00:00:00+00:00")
    git_repo.git("checkout", "-q", "-b", "side")
    s1 = git_repo.commit({"s.py": "1\n"}, when="2024-01-02T00:00:00+00:00")
    s2 = git_repo.commit({"s.py": "2\n"}, when="2024-01-03T00:00:00+00:00")
    git_repo.git("checkout", "-q", "main")
    main = git_repo.commit({"b.py": "1\n"}, when="2024-01-04T00:00:00+00:00")
    commits = GitCliAdapter(git_repo.path).commits_in_range(main, "side")
    assert [c.sha for c in commits] == [s1, s2]


def test_unified_diff_hunks(git_repo: GitRepo) -> None:
    base = git_repo.commit({"m.py": "a\nb\nc\n"})
    head = git_repo.commit({"m.py": "a\nc\n"})
    diff = GitCliAdapter(git_repo.path).unified_diff(base, head, ["m.py"])
    assert "@@ -2 +1,0 @@" in diff
    assert "\n-b\n" in diff


def test_blame_lines_maps_to_introducing_commits(git_repo: GitRepo) -> None:
    c1 = git_repo.commit({"m.py": "one = 1\n"})
    c2 = git_repo.commit({"m.py": "one = 1\ntwo = 2\n"})
    blame = GitCliAdapter(git_repo.path).blame_lines(c2, "m.py", [1, 2])
    assert blame == {1: c1, 2: c2}


def test_blame_ignores_whitespace_only_change(git_repo: GitRepo) -> None:
    c1 = git_repo.commit({"m.py": "def f():\n    return 1\n"})
    c2 = git_repo.commit({"m.py": "def f():\n        return 1\n"})
    assert GitCliAdapter(git_repo.path).blame_lines(c2, "m.py", [2]) == {2: c1}


def test_corrupt_timezone_offset_is_read_as_utc(git_repo: GitRepo) -> None:
    """Real history (psf/requests, 2011) has commits with offsets like +518:00."""
    parent = git_repo.commit({"a.py": "1\n"})
    tree = git_repo.git("rev-parse", f"{parent}^{{tree}}")
    raw = (
        f"tree {tree}\nparent {parent}\n"
        "author a <a@x> 1315449530 +51800\ncommitter a <a@x> 1315449530 +51800\n\nodd tz\n"
    )
    proc = subprocess.run(
        ["git", "-C", str(git_repo.path), "hash-object", "-t", "commit", "-w", "--literally",
         "--stdin"], input=raw.encode(), capture_output=True, check=True,
    )  # fmt: skip
    sha = proc.stdout.decode().strip()
    git_repo.git("update-ref", "refs/heads/main", sha)
    info = GitCliAdapter(git_repo.path).first_parent_commits(None, sha)[-1]
    assert info.authored_at.isoformat() == "2011-09-08T02:38:50+00:00"
    assert info.committed_at == info.authored_at
