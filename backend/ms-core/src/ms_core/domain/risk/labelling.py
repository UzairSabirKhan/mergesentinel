"""Change labelling (D-043, D-099–D-101): bug-fix detection, SZZ-inspired and revert-based."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from ms_core.domain.architecture.imports import language_for
from ms_core.domain.history.units import IntegrationUnit, unit_index
from ms_core.domain.risk.diff import nonblank_changed_lines, parse_unified_diff
from ms_core.ports.git import GitRepositoryPort

_FIX_WORDS = (
    "fix|fixes|fixed|fixing|bug|bugs|bugfix|bugfixes|patch|patches|patched|hotfix|hotfixes|"
    "defect|defects|error|errors|crash|crashes|crashed"
)
_FIX = re.compile(rf"\b(?:{_FIX_WORDS})\b|\bfixes\s+#\d+", re.IGNORECASE)
# Exclusions match the word and its inflections ("formatting", "renamed", "docs:").
_EXCLUDE = re.compile(r"\b(?:refactor|style|format|lint|cleanup|rename|docs|chore)\w*", re.I)


def is_bug_fix(message_line: str) -> bool:
    """D-043 keywords or ``fixes #N``, minus exclusions, never a ``Revert`` (D-101)."""
    line = message_line.strip()
    if not line or line.startswith("Revert"):
        return False
    return _FIX.search(line) is not None and _EXCLUDE.search(line) is None


# --- SZZ-inspired and revert-based labelling (D-042, D-043, D-099, D-100) ----------------------


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
REVERT_WINDOW_DAYS = 14
MIN_INTRODUCER_LINES = 3
_REVERTS = re.compile(r"This reverts commit ([0-9a-f]{7,40})")


class TrainingCancelled(Exception):
    """The caller's ``cancelled()`` check returned True (D-249)."""


@dataclass(frozen=True)
class UnitLabel:
    unit: str
    label: int
    confidence: Literal["high", "low", "none"]
    szz: bool
    revert: bool
    first_fix_at: datetime | None


@dataclass
class LabelStats:
    fixes: int = 0
    blamed_lines: int = 0
    unmapped_lines: int = 0
    reverts: int = 0
    revert_formats: dict[str, int] = field(default_factory=dict)
    delays_days: list[float] = field(default_factory=list)


def _days(later: datetime, earlier: datetime) -> float:
    return (later - earlier).total_seconds() / 86400.0


class ChangeLabeller:
    """CD-4b ChangeLabeller: bug fixes, SZZ introducers, revert introducers, labels."""

    def bug_fixes(self, units: list[IntegrationUnit]) -> list[IntegrationUnit]:
        return [u for u in units if u.base is not None and is_bug_fix(u.message_line)]

    @staticmethod
    def _supported_paths(git: GitRepositoryPort, base: str, head: str) -> list[str]:
        paths: set[str] = set()
        for change in git.changed_files(base, head):
            for path in (change.path, change.old_path):
                if path and language_for(path):
                    paths.add(path)
        return sorted(paths)

    def _hunks(self, git: GitRepositoryPort, unit: IntegrationUnit):
        base = unit.base or EMPTY_TREE
        paths = self._supported_paths(git, base, unit.sha)
        return parse_unified_diff(git.unified_diff(base, unit.sha, paths))

    def szz_introducers(
        self,
        git: GitRepositoryPort,
        fix: IntegrationUnit,
        index: dict[str, str],
        stats: LabelStats | None = None,
    ) -> set[str]:
        """Units that last touched the non-blank lines the fix removed or changed."""
        found: set[str] = set()
        assert fix.base is not None
        for hunk in self._hunks(git, fix):
            if not hunk.removed or not language_for(hunk.path):
                continue
            lines = [
                hunk.old_start + offset for offset, text in enumerate(hunk.removed) if text.strip()
            ]
            for sha in git.blame_lines(fix.base, hunk.path, lines).values():
                if stats is not None:
                    stats.blamed_lines += 1
                unit = index.get(sha)
                if unit is None:
                    if stats is not None:
                        stats.unmapped_lines += 1
                    continue
                if unit != fix.sha:
                    found.add(unit)
        return found

    def revert_introducers(
        self,
        units: list[IntegrationUnit],
        index: dict[str, str],
        stats: LabelStats | None = None,
    ) -> dict[str, datetime]:
        """Reverted unit → time of its first revert."""
        reverted: dict[str, datetime] = {}
        for unit in units:
            for message in unit.full_messages:
                for target in _REVERTS.findall(message):
                    owner = index.get(target) or next(
                        (u for sha, u in index.items() if sha.startswith(target)), None
                    )
                    if owner is None or owner == unit.sha:
                        continue
                    if stats is not None:
                        stats.reverts += 1
                        kind = 'Revert "…"' if message.startswith('Revert "') else "other"
                        stats.revert_formats[kind] = stats.revert_formats.get(kind, 0) + 1
                    previous = reverted.get(owner)
                    if previous is None or unit.merged_at < previous:
                        reverted[owner] = unit.merged_at
        return reverted

    def label(
        self,
        git: GitRepositoryPort,
        units: list[IntegrationUnit],
        window_days: int,
        cancelled: Callable[[], bool],
    ) -> tuple[dict[str, UnitLabel], LabelStats]:
        stats = LabelStats()
        index = unit_index(units)
        by_sha = {u.sha: u for u in units}
        nonblank: dict[str, int] = {}
        szz_first_fix: dict[str, datetime] = {}
        for fix in self.bug_fixes(units):
            if cancelled():
                raise TrainingCancelled("cancelled during labelling")
            stats.fixes += 1
            for sha in self.szz_introducers(git, fix, index, stats):
                intro = by_sha[sha]
                delay = _days(fix.merged_at, intro.merged_at)
                if delay < 0 or delay > window_days:
                    continue
                if sha not in nonblank:
                    nonblank[sha] = nonblank_changed_lines(self._hunks(git, intro))
                if nonblank[sha] < MIN_INTRODUCER_LINES:
                    continue
                stats.delays_days.append(delay)
                if sha not in szz_first_fix or fix.merged_at < szz_first_fix[sha]:
                    szz_first_fix[sha] = fix.merged_at
        if cancelled():
            raise TrainingCancelled("cancelled during labelling")
        reverted = {
            sha: when
            for sha, when in self.revert_introducers(units, index, stats).items()
            if 0 <= _days(when, by_sha[sha].merged_at) <= min(REVERT_WINDOW_DAYS, window_days)
        }
        result: dict[str, UnitLabel] = {}
        for unit in units:
            szz = unit.sha in szz_first_fix
            rev = unit.sha in reverted
            confidence: Literal["high", "low", "none"] = (
                "high" if szz and rev else "low" if szz or rev else "none"
            )
            dates = [d for d in (szz_first_fix.get(unit.sha), reverted.get(unit.sha)) if d]
            result[unit.sha] = UnitLabel(
                unit=unit.sha,
                label=int(szz or rev),
                confidence=confidence,
                szz=szz,
                revert=rev,
                first_fix_at=min(dates) if dates else None,
            )
        return result, stats
