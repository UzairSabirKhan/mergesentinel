"""Integration units (D-082) and their authors (D-243).

Every first-parent commit of the default branch is one unit. A merge commit owns the commits
its other parents brought in; a single-parent commit owns itself (squash merges, rebase merges
and direct pushes cannot be told apart in git, except that squash subjects end with "(#N)").
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ms_core.ports.git import CommitInfo, GitRepositoryPort

_SQUASH = re.compile(r"\(#\d+\)\s*$")
_BOTS = ("[bot]", "dependabot", "renovate")


@dataclass(frozen=True)
class IntegrationUnit:
    sha: str
    base: str | None
    kind: Literal["merge", "squash", "single"]
    commits: tuple[str, ...]
    author_name: str
    author_email: str
    merged_at: datetime
    message_line: str
    full_messages: tuple[str, ...]


def is_bot(name: str, email: str) -> bool:
    text = f"{name} {email}".lower()
    return any(marker in text for marker in _BOTS)


def _lines(message: str) -> list[str]:
    return [line.strip() for line in message.splitlines()]


# Subjects that tools write for a merge and that name only branches: GitHub's "Merge pull request
# #N from owner/branch", git's own defaults, Bitbucket's "Merged in branch (pull request #N)".
# A branch name would trigger keywords ("fix-toc", "patch-1"), so their line is the first body
# line (GitHub, GitLab and Bitbucket put the request's title there) or nothing.
_DEFAULT_MERGE = re.compile(
    r"^(Merge pull request #\d+ from "
    r"|Merge (remote-tracking |remote )?branch(es)? "
    r"|Merge (tag|commit) "
    r"|Merged in \S+ \(pull request #\d+\))"
)
_NOT_A_TITLE = re.compile(r"^(\* .*:$|#? ?Conflicts:)")


def _message_line(commit: CommitInfo, merge: bool) -> str:
    lines = _lines(commit.message)
    subject = lines[0] if lines else ""
    if merge and _DEFAULT_MERGE.match(subject):
        body = next((line for line in lines[1:] if line), "")
        return "" if _NOT_A_TITLE.match(body) else body
    return subject


def integration_units(git: GitRepositoryPort, tip: str) -> list[IntegrationUnit]:
    """Units of the first-parent history ending at ``tip``, oldest first."""
    units: list[IntegrationUnit] = []
    for commit in git.first_parent_commits(None, tip):
        base = commit.parents[0] if commit.parents else None
        if len(commit.parents) >= 2:
            side: dict[str, CommitInfo] = {}
            for parent in commit.parents[1:]:
                for c in git.commits_in_range(commit.parents[0], parent):
                    side.setdefault(c.sha, c)
            second = side.get(commit.parents[1])
            author = second if second is not None else commit
            units.append(
                IntegrationUnit(
                    sha=commit.sha,
                    base=base,
                    kind="merge",
                    commits=(commit.sha, *side),
                    author_name=author.author_name,
                    author_email=author.author_email,
                    merged_at=commit.committed_at,
                    message_line=_message_line(commit, merge=True),
                    full_messages=(commit.message, *(c.message for c in side.values())),
                )
            )
            continue
        subject = _message_line(commit, merge=False)
        units.append(
            IntegrationUnit(
                sha=commit.sha,
                base=base,
                kind="squash" if _SQUASH.search(subject) else "single",
                commits=(commit.sha,),
                author_name=commit.author_name,
                author_email=commit.author_email,
                merged_at=commit.committed_at,
                message_line=subject,
                full_messages=(commit.message,),
            )
        )
    return units


def unit_index(units: list[IntegrationUnit]) -> dict[str, str]:
    """Every commit SHA → the SHA of the unit that owns it."""
    index: dict[str, str] = {}
    for unit in units:
        for sha in unit.commits:
            index.setdefault(sha, unit.sha)
    return index
