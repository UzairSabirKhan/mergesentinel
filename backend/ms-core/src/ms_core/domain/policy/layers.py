"""Glob matching and layer assignment (Spec 01 §5.2)."""

import re
from collections.abc import Iterable
from functools import cache

from ms_core.domain.policy.errors import PolicyIssue
from ms_core.domain.policy.policy_set import PolicySet


@cache
def _compile(pattern: str) -> re.Pattern[str]:
    """``*`` within a segment, ``**`` zero or more segments, ``?`` one character."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:[^/]+/)*")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out))


def glob_match(pattern: str, path: str) -> bool:
    return _compile(pattern).fullmatch(path) is not None


def assign_layers(
    files: Iterable[str], policy_set: PolicySet
) -> tuple[dict[str, str], list[PolicyIssue]]:
    """Each file → the first layer (declaration order) with a matching pattern; W001 per overlap."""
    assigned: dict[str, str] = {}
    overlaps: set[tuple[str, str]] = set()
    order = policy_set.layer_order
    for path in sorted(files):
        matching = [
            name
            for name in order
            if any(glob_match(p, path) for p in policy_set.layers[name].patterns)
        ]
        if not matching:
            continue
        assigned[path] = matching[0]
        overlaps.update((matching[0], other) for other in matching[1:])
    issues = []
    for first, other in sorted(
        overlaps, key=lambda pair: (order.index(pair[0]), order.index(pair[1]))
    ):
        decl = policy_set.layers[other]
        message = f"files match both '{first}' and '{other}'; '{first}' was used"
        issues.append(PolicyIssue("W001", decl.line, message, decl.file))
    return assigned, issues
