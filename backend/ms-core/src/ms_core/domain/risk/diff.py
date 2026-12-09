"""Parsing ``git diff -U0`` output into hunks."""

import re
from dataclasses import dataclass

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class Hunk:
    path: str  # path on the old side (what blame at the base must use)
    new_path: str
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    removed: tuple[str, ...]
    added: tuple[str, ...]


_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def _unquote(raw: str) -> str:
    """Undo git's C-style quoting of a path (``core.quotePath``): escapes and octal bytes."""
    body, out, i = raw[1:-1], bytearray(), 0
    while i < len(body):
        char = body[i]
        if char == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt in "01234567":
                out.append(int(body[i + 1 : i + 4], 8))
                i += 4
                continue
            out.append(_ESCAPES.get(nxt, ord(nxt)))
            i += 2
            continue
        out += char.encode("utf-8", "surrogateescape")
        i += 1
    return out.decode("utf-8", "surrogateescape")


def _strip_prefix(raw: str) -> str | None:
    # git ends a name that contains a space with a TAB, and C-quotes unusual names (review I1).
    raw = raw.rstrip("\n").removesuffix("\t")
    if raw.startswith('"') and raw.endswith('"') and len(raw) >= 2:
        raw = _unquote(raw)
    if raw == "/dev/null":
        return None
    return raw[2:] if raw[:2] in ("a/", "b/") else raw


def parse_unified_diff(text: str) -> list[Hunk]:
    hunks: list[Hunk] = []
    old_path: str | None = None
    new_path: str | None = None
    current: dict | None = None

    def close() -> None:
        nonlocal current
        if current is not None:
            hunks.append(
                Hunk(
                    path=current["path"],
                    new_path=current["new_path"],
                    old_start=current["old_start"],
                    old_len=current["old_len"],
                    new_start=current["new_start"],
                    new_len=current["new_len"],
                    removed=tuple(current["removed"]),
                    added=tuple(current["added"]),
                )
            )
            current = None

    for line in text.split("\n"):
        if line.startswith("diff --git "):
            close()
            old_path = new_path = None
        elif line.startswith("--- ") and current is None:
            old_path = _strip_prefix(line[4:])
        elif line.startswith("+++ ") and current is None:
            new_path = _strip_prefix(line[4:])
        elif match := _HUNK.match(line):
            close()
            o_start, o_len, n_start, n_len = match.groups()
            current = {
                "path": old_path if old_path is not None else (new_path or ""),
                "new_path": new_path if new_path is not None else (old_path or ""),
                "old_start": int(o_start),
                "old_len": 1 if o_len is None else int(o_len),
                "new_start": int(n_start),
                "new_len": 1 if n_len is None else int(n_len),
                "removed": [],
                "added": [],
            }
        elif current is not None and line.startswith("-"):
            current["removed"].append(line[1:])
        elif current is not None and line.startswith("+"):
            current["added"].append(line[1:])
    close()
    return hunks


def nonblank_changed_lines(hunks: list[Hunk]) -> int:
    return sum(1 for h in hunks for text in (*h.removed, *h.added) if text.strip())
