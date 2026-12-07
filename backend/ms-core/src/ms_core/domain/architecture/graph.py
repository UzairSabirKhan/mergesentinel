"""File-level dependency graph (Spec 01 §6; D-234: fan-in/fan-out count file nodes only)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property

from ms_core.domain.architecture.imports import ImportRef

PACKAGE_PREFIX = "package:"


def is_package(node: str) -> bool:
    return node.startswith(PACKAGE_PREFIX)


@dataclass(frozen=True)
class DependencyGraph:
    """Nodes are repo-relative paths of supported files plus ``package:<name>`` targets.

    ``refs`` caches each file's parsed imports so ``update_graph`` can re-resolve without
    re-parsing; ``lines`` keeps the first source line of each edge for messages.
    """

    files: frozenset[str]
    edges: frozenset[tuple[str, str]]
    lines: Mapping[tuple[str, str], int] = field(default_factory=dict)
    skipped: frozenset[str] = frozenset()
    refs: Mapping[str, tuple[ImportRef, ...]] = field(default_factory=dict, compare=False)

    @classmethod
    def from_edges(
        cls, files: Iterable[str], edges: Iterable[tuple[str, str]]
    ) -> DependencyGraph:
        return cls(frozenset(files), frozenset(edges))

    @cached_property
    def _out(self) -> dict[str, set[str]]:
        out: dict[str, set[str]] = {}
        for src, dst in self.edges:
            out.setdefault(src, set()).add(dst)
        return out

    @cached_property
    def _in(self) -> dict[str, set[str]]:
        inc: dict[str, set[str]] = {}
        for src, dst in self.edges:
            if not is_package(dst):
                inc.setdefault(dst, set()).add(src)
        return inc

    def targets(self, file: str) -> set[str]:
        """Everything ``file`` imports, packages included."""
        return set(self._out.get(file, ()))

    def file_targets(self, file: str) -> set[str]:
        return {t for t in self._out.get(file, ()) if not is_package(t)}

    def dependents(self, file: str) -> set[str]:
        """Files other than ``file`` with an edge into it."""
        return set(self._in.get(file, ())) - {file}

    def fan_out(self, file: str) -> int:
        return len(self.file_targets(file) - {file})

    def fan_in(self, file: str) -> int:
        return len(self.dependents(file))

    def line_of(self, src: str, dst: str) -> int | None:
        return self.lines.get((src, dst))
