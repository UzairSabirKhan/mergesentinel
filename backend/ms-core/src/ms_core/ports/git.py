"""GitRepositoryPort: read-only access to a repository's history (D-116, D-117, CON-8)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

# The empty tree (SHA-1 object format): the "base" of a repository's root commit.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


class DefaultBranchUnknown(Exception):
    """``refs/remotes/origin/HEAD`` is not set, so the default branch cannot be found."""


class GitCommandError(Exception):
    """A git command failed; the message carries git's stderr."""


@dataclass(frozen=True)
class ChangedFile:
    path: str
    old_path: str | None
    added: int
    deleted: int
    status: str  # A, M, D, R (rename), C (copy), T (type change)


@dataclass(frozen=True)
class CommitInfo:
    sha: str
    parents: tuple[str, ...]
    author_name: str
    author_email: str
    authored_at: datetime
    message: str
    committed_at: datetime


@runtime_checkable
class GitRepositoryPort(Protocol):
    def default_branch(self) -> str: ...

    def merge_base(self, a: str, b: str) -> str: ...

    def resolve(self, rev: str) -> str: ...

    def list_files(self, rev: str) -> list[str]: ...

    def read_file(self, rev: str, path: str) -> bytes: ...

    def read_files(self, rev: str, paths: list[str]) -> dict[str, bytes]: ...

    def changed_files(self, base: str, head: str) -> list[ChangedFile]: ...

    def is_shallow(self) -> bool: ...

    def has_uncommitted_changes(self) -> bool: ...

    def first_parent_commits(self, since: str | None, until: str) -> list[CommitInfo]: ...

    def commits_in_range(self, exclude: str, include: str) -> list[CommitInfo]: ...

    def unified_diff(self, base: str, head: str, paths: list[str]) -> str: ...

    def blame_lines(self, rev: str, path: str, lines: list[int]) -> dict[int, str]: ...
