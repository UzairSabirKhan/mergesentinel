"""ArchitectureAnalyzer (CD-4b): builds and incrementally updates the dependency graph."""

from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.architecture.impact import ChangeImpact, change_impact
from ms_core.domain.architecture.imports import ImportRef, extract_imports, language_for
from ms_core.domain.architecture.resolve import resolve_import
from ms_core.ports.git import ChangedFile, GitRepositoryPort


class ArchitectureAnalyzer:
    def build_graph(self, git: GitRepositoryPort, rev: str) -> DependencyGraph:
        """Full graph at ``rev``: every supported file read in one batch (PER-10)."""
        files = frozenset(p for p in git.list_files(rev) if language_for(p))
        refs, skipped = self._parse(git, rev, sorted(files))
        return self._assemble(files, refs, skipped)

    def update_graph(
        self,
        graph: DependencyGraph,
        git: GitRepositoryPort,
        rev: str,
        changed: list[ChangedFile],
    ) -> DependencyGraph:
        """Graph at ``rev`` from the graph at the previous revision (D-104).

        Only changed files are re-parsed; every file's cached imports are re-resolved, because
        adding or deleting a file can change what an unchanged file's import points to.
        """
        files = set(graph.files)
        refs = dict(graph.refs)
        skipped = set(graph.skipped)
        to_parse: list[str] = []
        for change in changed:
            removed = [change.old_path] if change.status == "R" and change.old_path else []
            if change.status == "D":
                removed.append(change.path)
            for path in removed:
                files.discard(path)
                refs.pop(path, None)
                skipped.discard(path)
            if change.status != "D" and language_for(change.path):
                files.add(change.path)
                to_parse.append(change.path)
        new_refs, new_skipped = self._parse(git, rev, sorted(set(to_parse)))
        for path in to_parse:
            skipped.discard(path)
        refs.update(new_refs)
        skipped |= new_skipped
        return self._assemble(frozenset(files), refs, frozenset(skipped))

    def change_impact(
        self, base: DependencyGraph, head: DependencyGraph, changed: list[ChangedFile]
    ) -> ChangeImpact:
        """Change Impact Score of a (base, head) pair (Spec 01 §6, FR5.3)."""
        return change_impact(base, head, changed)

    @staticmethod
    def _parse(
        git: GitRepositoryPort, rev: str, paths: list[str]
    ) -> tuple[dict[str, tuple[ImportRef, ...]], frozenset[str]]:
        contents = git.read_files(rev, paths)
        refs: dict[str, tuple[ImportRef, ...]] = {}
        skipped: set[str] = set()
        for path in paths:
            source = contents[path]
            try:
                source.decode("utf-8")
            except UnicodeDecodeError:
                skipped.add(path)
                refs[path] = ()
                continue
            refs[path] = tuple(extract_imports(path, source))
        return refs, frozenset(skipped)

    @staticmethod
    def _assemble(
        files: frozenset[str],
        refs: dict[str, tuple[ImportRef, ...]],
        skipped: frozenset[str],
    ) -> DependencyGraph:
        edges: set[tuple[str, str]] = set()
        lines: dict[tuple[str, str], int] = {}
        for src in sorted(files):
            for ref in refs.get(src, ()):
                for dst in resolve_import(src, ref, files):
                    edge = (src, dst)
                    edges.add(edge)
                    lines.setdefault(edge, ref.line)
        return DependencyGraph(files, frozenset(edges), lines, skipped, refs)
