"""GitCliAdapter: GitRepositoryPort over the ``git`` executable, read-only subcommands only."""

import subprocess
from datetime import datetime
from pathlib import Path

from ms_core.ports.git import ChangedFile, CommitInfo, DefaultBranchUnknown, GitCommandError

_FIELD = "\x1f"


class GitCliAdapter:
    """Runs ``git -C <repo> <read-only subcommand>``; every path list is NUL-separated."""

    def __init__(self, repo_path: Path) -> None:
        self._repo = Path(repo_path)

    def _run(self, *args: str, stdin: bytes | None = None) -> bytes:
        proc = subprocess.run(
            ["git", "-C", str(self._repo), *args],
            input=stdin,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            message = proc.stderr.decode("utf-8", "replace").strip()
            raise GitCommandError(f"git {args[0]} failed: {message}")
        return proc.stdout

    def _text(self, *args: str) -> str:
        return self._run(*args).decode("utf-8").strip()

    def default_branch(self) -> str:
        proc = subprocess.run(
            ["git", "-C", str(self._repo), "symbolic-ref", "-q", "refs/remotes/origin/HEAD"],
            capture_output=True,
            check=False,
        )
        ref = proc.stdout.decode("utf-8").strip()
        if proc.returncode != 0 or not ref:
            raise DefaultBranchUnknown("default branch unknown; pass --base")
        return ref.removeprefix("refs/remotes/")

    def merge_base(self, a: str, b: str) -> str:
        return self._text("merge-base", a, b)

    def resolve(self, rev: str) -> str:
        return self._text("rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}")

    def list_files(self, rev: str) -> list[str]:
        out = self._run("ls-tree", "-r", "-z", "--name-only", "--full-tree", rev)
        return sorted(p for p in out.decode("utf-8").split("\0") if p)

    def read_file(self, rev: str, path: str) -> bytes:
        return self._run("show", f"{rev}:{path}")

    def read_files(self, rev: str, paths: list[str]) -> dict[str, bytes]:
        if not paths:
            return {}
        request = "".join(f"{rev}:{p}\n" for p in paths).encode("utf-8")
        out = self._run("cat-file", "--batch", stdin=request)
        result: dict[str, bytes] = {}
        pos = 0
        for path in paths:
            header_end = out.index(b"\n", pos)
            header = out[pos:header_end].split()
            if header[-1] == b"missing":
                raise GitCommandError(f"git cat-file: {rev}:{path} missing")
            size = int(header[2])
            start = header_end + 1
            result[path] = out[start : start + size]
            pos = start + size + 1
        return result

    def changed_files(self, base: str, head: str) -> list[ChangedFile]:
        status_out = self._run("diff", "--name-status", "-z", "-M", base, head).decode("utf-8")
        tokens = status_out.split("\0")
        statuses: dict[str, tuple[str, str | None]] = {}
        i = 0
        while i < len(tokens) and tokens[i]:
            code = tokens[i]
            if code[0] in "RC":
                statuses[tokens[i + 2]] = (code[0], tokens[i + 1])
                i += 3
            else:
                statuses[tokens[i + 1]] = (code[0], None)
                i += 2
        numstat_out = self._run("diff", "--numstat", "-z", "-M", base, head).decode("utf-8")
        counts: dict[str, tuple[int, int]] = {}
        tokens = numstat_out.split("\0")
        i = 0
        while i < len(tokens) and tokens[i]:
            added, deleted, path = tokens[i].split("\t", 2)
            if path == "":  # rename/copy: old and new paths follow as separate tokens
                path = tokens[i + 2]
                i += 3
            else:
                i += 1
            counts[path] = (_count(added), _count(deleted))
        return [
            ChangedFile(path, old, *counts.get(path, (0, 0)), status)
            for path, (status, old) in sorted(statuses.items())
        ]

    def is_shallow(self) -> bool:
        return self._text("rev-parse", "--is-shallow-repository") == "true"

    def has_uncommitted_changes(self) -> bool:
        return self._run("status", "--porcelain", "-z", "--untracked-files=no") != b""

    def first_parent_commits(self, since: str | None, until: str) -> list[CommitInfo]:
        rng = f"{since}..{until}" if since else until
        fmt = _FIELD.join(["%H", "%P", "%aN", "%aE", "%aI", "%B"])
        out = self._run("log", "--first-parent", "--reverse", "-z", f"--format={fmt}", rng)
        commits: list[CommitInfo] = []
        for entry in out.decode("utf-8").split("\0"):
            if not entry:
                continue
            sha, parents, name, email, date, message = entry.split(_FIELD, 5)
            commits.append(
                CommitInfo(
                    sha=sha,
                    parents=tuple(parents.split()),
                    author_name=name,
                    author_email=email,
                    authored_at=datetime.fromisoformat(date),
                    message=message.strip(),
                )
            )
        return commits


def _count(value: str) -> int:
    return 0 if value == "-" else int(value)
