"""Integration units and authors (D-082, D-243, D-109 bot filter)."""

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.history.units import integration_units, is_bot, unit_index
from tests.conftest import GitRepo


def _merge(repo: GitRepo, branches: list[str], subject: str, body: str, when: str) -> str:
    env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when,
           "GIT_AUTHOR_NAME": "merger", "GIT_AUTHOR_EMAIL": "merger@x",
           "GIT_COMMITTER_NAME": "merger", "GIT_COMMITTER_EMAIL": "merger@x"}  # fmt: skip
    repo.git("merge", "-q", "--no-ff", "-m", subject, "-m", body, *branches, env=env)
    return repo.git("rev-parse", "HEAD")


def units_of(repo: GitRepo):
    git = GitCliAdapter(repo.path)
    return integration_units(git, git.resolve("HEAD"))


def test_squash_unit(git_repo: GitRepo) -> None:
    git_repo.commit({"a.py": "1\n"}, msg="init")
    sha = git_repo.commit(
        {"a.py": "2\n"}, msg="Fix parser (#12)\n\n* fix\n* docs", author="b <b@x>"
    )
    unit = units_of(git_repo)[-1]
    assert (unit.sha, unit.kind, unit.message_line, unit.commits) == (
        sha,
        "squash",
        "Fix parser (#12)",
        (sha,),
    )
    assert unit.author_email == "b@x"


def test_merge_unit_owns_branch_commits_and_uses_pr_title(git_repo: GitRepo) -> None:
    root = git_repo.commit({"a.py": "1\n"}, msg="init", when="2024-01-01T00:00:00+00:00")
    git_repo.git("checkout", "-q", "-b", "fix-x")
    b1 = git_repo.commit({"b.py": "1\n"}, author="dev <dev@x>", when="2024-01-02T00:00:00+00:00")
    b2 = git_repo.commit({"b.py": "2\n"}, author="dev <dev@x>", when="2024-01-03T00:00:00+00:00")
    git_repo.git("checkout", "-q", "main")
    merge = _merge(git_repo, ["fix-x"], "Merge pull request #3 from u/fix-x", "Add retries",
                   "2024-01-04T00:00:00+00:00")  # fmt: skip
    unit = units_of(git_repo)[-1]
    assert unit.sha == merge
    assert unit.kind == "merge"
    assert unit.base == root
    assert unit.message_line == "Add retries"
    assert (unit.author_name, unit.author_email) == ("dev", "dev@x")
    assert set(unit.commits) == {merge, b1, b2}
    assert unit.merged_at.isoformat() == "2024-01-04T00:00:00+00:00"


@pytest.mark.parametrize(
    ("subject", "body", "line"),
    [
        ("Merge branch 'fix-toc'", "", ""),  # git's default subject: only a branch name
        (
            "Merge branch 'fix-x' into 'main'",
            "Speed up routing\n\nSee merge request g/p!7",
            "Speed up routing",
        ),
        ("Merge remote-tracking branch 'origin/bugs/x'", "* origin/bugs/x:\n  fix y", ""),
        ("Merged in hotfix/x (pull request #12)", "Tidy docs", "Tidy docs"),
        (
            "fix provide_automatic_options override (#5917)",
            "",
            "fix provide_automatic_options override (#5917)",
        ),
    ],
)
def test_merge_message_line_never_uses_a_branch_name(
    git_repo: GitRepo, subject: str, body: str, line: str
) -> None:
    # Final review (Task 2 ruling reversed): the spec ignores GitHub's default subject because the
    # branch name would trigger keywords; git, GitLab and Bitbucket defaults carry the same leak.
    git_repo.commit({"a.py": "1\n"}, msg="init")
    git_repo.git("checkout", "-q", "-b", "topic")
    git_repo.commit({"b.py": "1\n"})
    git_repo.git("checkout", "-q", "main")
    _merge(git_repo, ["topic"], subject, body, "2024-01-05T00:00:00+00:00")
    assert units_of(git_repo)[-1].message_line == line


def test_single_parent_without_pr_number_is_single(git_repo: GitRepo) -> None:
    root = git_repo.commit({"a.py": "1\n"}, msg="init")
    git_repo.commit({"a.py": "2\n"}, msg="Tweak things")
    first, second = units_of(git_repo)
    assert (first.kind, first.base) == ("single", None)
    assert (second.kind, second.base) == ("single", root)


def test_octopus_merge_is_one_unit(git_repo: GitRepo) -> None:
    git_repo.commit({"a.py": "1\n"}, msg="init")
    for name in ("one", "two"):
        git_repo.git("checkout", "-q", "-b", name, "main")
        git_repo.commit({f"{name}.py": "1\n"}, author=f"{name} <{name}@x>")
    git_repo.git("checkout", "-q", "main")
    _merge(git_repo, ["one", "two"], "Merge branches", "", "2024-01-06T00:00:00+00:00")
    units = units_of(git_repo)
    assert len(units) == 2
    assert units[-1].kind == "merge"
    assert units[-1].author_email == "one@x"
    assert len(units[-1].commits) == 3


def test_unit_index_maps_branch_commits(git_repo: GitRepo) -> None:
    git_repo.commit({"a.py": "1\n"}, msg="init")
    git_repo.git("checkout", "-q", "-b", "side")
    branch = git_repo.commit({"b.py": "1\n"})
    git_repo.git("checkout", "-q", "main")
    merge = _merge(git_repo, ["side"], "Merge pull request #1 from x/side", "t",
                   "2024-01-07T00:00:00+00:00")  # fmt: skip
    index = unit_index(units_of(git_repo))
    assert index[branch] == merge
    assert index[merge] == merge


def test_mailmap_author_identity(git_repo: GitRepo) -> None:
    git_repo.commit({".mailmap": "Canon <canon@x> <alias@x>\n"}, msg="init")
    git_repo.commit({"a.py": "1\n"}, author="alias <alias@x>")
    assert (units_of(git_repo)[-1].author_name, units_of(git_repo)[-1].author_email) == (
        "Canon",
        "canon@x",
    )


@pytest.mark.parametrize(
    ("name", "email", "bot"),
    [
        ("dependabot[bot]", "49699333+dependabot[bot]@users.noreply.github.com", True),
        ("renovate-bot", "bot@renovateapp.com", True),
        ("Alice", "alice@example.com", False),
    ],
)
def test_is_bot(name: str, email: str, bot: bool) -> None:
    assert is_bot(name, email) is bot
