"""Import resolution and the dependency graph (Spec 01 §6; D-097, D-104, D-116, D-234)."""

import pytest

from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.architecture.analyzer import ArchitectureAnalyzer
from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.architecture.imports import ImportRef
from ms_core.domain.architecture.resolve import resolve_import
from tests.conftest import GitRepo


def files(*paths: str) -> frozenset[str]:
    return frozenset(paths)


# --- resolve_import -------------------------------------------------------------------------


def test_python_absolute_from_root() -> None:
    fs = files("app/main.py", "pkg/mod.py")
    assert resolve_import("app/main.py", ImportRef("pkg.mod", 1, "py_abs"), fs) == ("pkg/mod.py",)


def test_python_absolute_from_src() -> None:
    fs = files("src/app/main.py", "src/pkg/mod.py")
    ref = ImportRef("pkg.mod", 1, "py_abs")
    assert resolve_import("src/app/main.py", ref, fs) == ("src/pkg/mod.py",)


def test_python_module_file_preferred_over_package() -> None:
    fs = files("m.py", "x.py", "x/__init__.py")
    assert resolve_import("m.py", ImportRef("x", 1, "py_abs"), fs) == ("x.py",)


def test_python_package_init() -> None:
    fs = files("m.py", "x/__init__.py")
    assert resolve_import("m.py", ImportRef("x", 1, "py_abs"), fs) == ("x/__init__.py",)


def test_python_from_import_submodules_before_package() -> None:
    fs = files("m.py", "pkg/__init__.py", "pkg/a.py", "pkg/b/__init__.py")
    ref = ImportRef("pkg", 1, "py_abs", ("a", "b", "CONST"))
    assert resolve_import("m.py", ref, fs) == ("pkg/a.py", "pkg/b/__init__.py", "pkg/__init__.py")


def test_python_relative_parent() -> None:
    fs = files("pkg/sub/m.py", "pkg/x.py", "pkg/__init__.py")
    ref = ImportRef("..x", 1, "py_rel", ("y",))
    assert resolve_import("pkg/sub/m.py", ref, fs) == ("pkg/x.py",)


def test_python_relative_dot_names() -> None:
    fs = files("pkg/m.py", "pkg/sib.py", "pkg/__init__.py")
    ref = ImportRef(".", 1, "py_rel", ("sib",))
    assert resolve_import("pkg/m.py", ref, fs) == ("pkg/sib.py",)


def test_python_relative_beyond_root_unresolved() -> None:
    assert resolve_import("m.py", ImportRef("...x", 1, "py_rel"), files("m.py")) == ()


def test_python_unresolved_absolute_is_package_top_level() -> None:
    ref = ImportRef("requests.adapters", 1, "py_abs")
    assert resolve_import("m.py", ref, files("m.py")) == ("package:requests",)


def test_js_relative_extension_order() -> None:
    fs = files("src/m.js", "src/a.ts", "src/a.js")
    assert resolve_import("src/m.js", ImportRef("./a", 1, "js"), fs) == ("src/a.ts",)


def test_js_exact_path_first() -> None:
    fs = files("src/m.js", "src/a.js", "src/a.js.ts")
    assert resolve_import("src/m.js", ImportRef("./a.js", 1, "js"), fs) == ("src/a.js",)


@pytest.mark.parametrize(
    ("spec", "present", "expected"),
    [
        ("./b.js", "src/b.ts", ("src/b.ts",)),
        ("./b.js", "src/b.tsx", ("src/b.tsx",)),
        ("./c.jsx", "src/c.tsx", ("src/c.tsx",)),
        ("./dir/index.js", "src/dir/index.ts", ("src/dir/index.ts",)),
        ("./b.js", "src/other.ts", ()),
    ],
)
def test_js_specifier_resolves_to_ts_source(spec: str, present: str, expected: tuple) -> None:
    """NodeNext / ESM TypeScript imports name the emitted .js file; the source is .ts or .tsx
    (Uzair, 2026-12-11; whole-codebase review #4). An existing exact file still wins."""
    fs = files("src/m.ts", present)
    assert resolve_import("src/m.ts", ImportRef(spec, 1, "js"), fs) == expected


def test_js_directory_index() -> None:
    fs = files("src/m.ts", "src/dir/index.tsx")
    assert resolve_import("src/m.ts", ImportRef("./dir", 1, "js"), fs) == ("src/dir/index.tsx",)


def test_js_parent_relative() -> None:
    fs = files("src/a/m.ts", "src/lib.ts")
    assert resolve_import("src/a/m.ts", ImportRef("../lib", 1, "js"), fs) == ("src/lib.ts",)


@pytest.mark.parametrize(
    ("spec", "package"),
    [("@s/p/x", "package:@s/p"), ("lodash/fp", "package:lodash"), ("react", "package:react")],
)
def test_js_bare_specifier_package(spec: str, package: str) -> None:
    assert resolve_import("m.js", ImportRef(spec, 1, "js"), files("m.js")) == (package,)


def test_js_unresolved_relative_dropped() -> None:
    assert resolve_import("m.js", ImportRef("./styles.css", 1, "js"), files("m.js")) == ()


# --- DependencyGraph ------------------------------------------------------------------------


def test_fan_in_fan_out_count_file_nodes_only() -> None:
    graph = DependencyGraph.from_edges(
        files("a.py", "b.py", "c.py"),
        {
            ("a.py", "b.py"),
            ("a.py", "c.py"),
            ("a.py", "package:os"),
            ("c.py", "b.py"),
            ("b.py", "b.py"),
        },
    )
    assert graph.fan_out("a.py") == 2
    assert graph.fan_in("b.py") == 2
    assert graph.fan_out("b.py") == 0
    assert graph.dependents("b.py") == {"a.py", "c.py"}


# --- build_graph / update_graph on real repositories -----------------------------------------


def test_build_graph_from_fixture_repo(git_repo: GitRepo) -> None:
    sha = git_repo.commit(
        {
            "app/api.py": "from app import service\nimport requests\n",
            "app/service.py": "from .data import repo\n",
            "app/data/repo.py": "import os\n",
            "app/__init__.py": "",
            "app/data/__init__.py": "",
            "web/main.tsx": "import { h } from './util';\nimport React from 'react';\n",
            "web/util.ts": "export const h = 1;\n",
            "docs/readme.md": "import nothing\n",
        }
    )
    graph = ArchitectureAnalyzer().build_graph(GitCliAdapter(git_repo.path), sha)
    assert "docs/readme.md" not in graph.files
    assert graph.edges == {
        ("app/api.py", "app/service.py"),
        ("app/api.py", "package:requests"),
        ("app/service.py", "app/data/repo.py"),
        ("app/data/repo.py", "package:os"),
        ("web/main.tsx", "web/util.ts"),
        ("web/main.tsx", "package:react"),
    }
    assert graph.line_of("app/api.py", "package:requests") == 2


def test_non_utf8_file_is_skipped_and_listed(git_repo: GitRepo) -> None:
    (git_repo.path / "latin.py").write_bytes(b"import a\nx = '\xe9'\n")
    git_repo.git("add", "latin.py")
    sha = git_repo.commit({"ok.py": "import latin\n"})
    graph = ArchitectureAnalyzer().build_graph(GitCliAdapter(git_repo.path), sha)
    assert graph.skipped == frozenset({"latin.py"})
    assert ("ok.py", "latin.py") in graph.edges
    assert not any(src == "latin.py" for src, _ in graph.edges)


def test_full_and_incremental_graph_equal(git_repo: GitRepo) -> None:
    steps: list[dict[str, str | None]] = [
        {"a.py": "import util\n", "b.py": "from pkg import x\n"},
        {"util.py": "import os\n"},  # resolves a.py's import
        {"pkg/__init__.py": "", "pkg/x.py": "from . import y\n"},
        {"pkg/y.py": "from ..a import f\n"},
        {"b.py": "from pkg import x, y\n"},
        {"web/i.ts": "import './c';\n"},
        {"web/c.tsx": "import '../lib';\n"},
        {"lib/index.js": "require('x');\n"},
        {"util.py": None},  # a.py falls back to package
        {"web/c.tsx": "import '../lib';\nimport './d';\n", "web/d.js": ""},
        {"x.py": "import pkg\n"},
        {"pkg/__init__.py": None},
        {"src/q.py": "import pkg.x\n"},
        {"src/pkg/x.py": ""},  # shadows? root wins
        {"a.py": "import util\nimport q\n"},
        {"lib/index.js": None},
        {"web/i.ts": "import './c';\nimport '../lib';\n"},
        {"c.py": "from .missing import z\n"},
        {"pkg/y.py": None},
        {"b.py": "import a, x\n"},
    ]
    git = GitCliAdapter(git_repo.path)
    analyzer = ArchitectureAnalyzer()
    previous = git_repo.commit(steps[0], msg="step 0")
    incremental = analyzer.build_graph(git, previous)
    for i, step in enumerate(steps[1:], start=1):
        sha = git_repo.commit(step, msg=f"step {i}")
        changed = git.changed_files(previous, sha)
        incremental = analyzer.update_graph(incremental, git, sha, changed)
        full = analyzer.build_graph(git, sha)
        assert incremental == full, f"graphs differ after step {i}"
        previous = sha


def test_incremental_handles_rename(git_repo: GitRepo) -> None:
    git = GitCliAdapter(git_repo.path)
    analyzer = ArchitectureAnalyzer()
    body = "".join(f"v{i} = {i}\n" for i in range(30))
    base = git_repo.commit({"m.py": "import old\n", "old.py": body})
    git_repo.git("mv", "old.py", "new.py")
    head = git_repo.commit({"m.py": "import new\n"})
    changed = git.changed_files(base, head)
    assert any(c.status == "R" for c in changed)
    updated = analyzer.update_graph(analyzer.build_graph(git, base), git, head, changed)
    assert updated == analyzer.build_graph(git, head)
    assert ("m.py", "new.py") in updated.edges


def test_submodule_added_in_change_does_not_break_update(git_repo: GitRepo) -> None:
    git = GitCliAdapter(git_repo.path)
    analyzer = ArchitectureAnalyzer()
    base = git_repo.commit({"a.py": "import b\n", "b.py": ""})
    git_repo.git("update-index", "--add", "--cacheinfo", f"160000,{base},vendor/chart.js")
    head = git_repo.commit({})
    changed = git.changed_files(base, head)
    updated = analyzer.update_graph(analyzer.build_graph(git, base), git, head, changed)
    assert updated == analyzer.build_graph(git, head)
    assert "vendor/chart.js" not in updated.files
