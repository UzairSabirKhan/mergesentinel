"""Policy model and evaluation (Spec 01 §5.2, §6; D-063, D-094, D-095, D-122, D-182).

Every PolicySet is built in Python: the parser comes later (D-095).
"""

import pytest

from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.config import Config
from ms_core.domain.policy.ast import DenyRule, LayerDecl
from ms_core.domain.policy.evaluator import PolicyEvaluator, Violation
from ms_core.domain.policy.layers import assign_layers, glob_match
from ms_core.domain.policy.policy_set import PolicySet

CONFIG = Config()
EVAL = PolicyEvaluator()


def policy(
    layers: dict[str, tuple[str, ...]],
    allows: tuple[tuple[str, str], ...] = (),
    denies: tuple[DenyRule, ...] = (),
) -> PolicySet:
    decls = {
        name: LayerDecl(name, pats, i + 1, "p.apl") for i, (name, pats) in enumerate(layers.items())
    }
    return PolicySet(
        layers=decls,
        allows=frozenset(allows),
        denies=denies,
        issues=(),
        layer_order=tuple(layers),
    )


def deny(
    src: str,
    dst: str,
    *,
    transitive: bool = False,
    package: bool = False,
    severity: str | None = None,
) -> DenyRule:
    return DenyRule(src, dst, package, transitive, severity, 1, "p.apl")


def graph(edges: set[tuple[str, str]], extra: tuple[str, ...] = ()) -> DependencyGraph:
    nodes = {n for e in edges for n in e if not n.startswith("package:")} | set(extra)
    return DependencyGraph.from_edges(nodes, edges)


LAYERS = {"api": ("src/api/**",), "service": ("src/services/**",), "data": ("src/data/**",)}
CLOSED = policy(LAYERS, allows=(("api", "service"), ("service", "data")))


def rules(violations: list[Violation]) -> list[tuple[str, str, str]]:
    return [v.identity() for v in violations]


# --- globs and layers -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pattern", "path", "matches"),
    [
        ("src/api/**", "src/api/x.py", True),
        ("src/api/**", "src/api/a/b/c.py", True),
        ("src/api/**", "src/apix/y.py", False),
        ("src/*.py", "src/a.py", True),
        ("src/*.py", "src/a/b.py", False),
        ("src/**/x.py", "src/x.py", True),
        ("src/**/x.py", "src/a/b/x.py", True),
        ("src/?.py", "src/a.py", True),
        ("src/?.py", "src/ab.py", False),
        ("Src/**", "src/a.py", False),
    ],
)
def test_glob_match(pattern: str, path: str, matches: bool) -> None:
    assert glob_match(pattern, path) is matches


def test_closed_layers() -> None:
    assert CLOSED.closed_layers() == frozenset({"api", "service"})


def test_overlapping_layers_W001_first_match_used() -> None:
    ps = policy({"core": ("src/**",), "api": ("src/api/**",), "web": ("web/**",)})
    layers, issues = assign_layers(["src/api/a.py", "src/b.py", "web/c.ts", "x.py"], ps)
    assert layers == {"src/api/a.py": "core", "src/b.py": "core", "web/c.ts": "web"}
    assert [(i.code, i.line, i.file) for i in issues] == [("W001", 2, "p.apl")]
    assert issues[0].message == "files match both 'core' and 'api'; 'core' was used"


# --- direct rules ----------------------------------------------------------------------------


def test_analyze_reports_closed_layer_violation() -> None:
    base = graph({("src/api/a.py", "src/services/s.py")}, extra=("src/data/d.py",))
    head = graph({("src/api/a.py", "src/services/s.py"), ("src/api/a.py", "src/data/d.py")})
    found = EVAL.new_violations(CLOSED, base, head, CONFIG)
    assert rules(found) == [("closed:api", "src/api/a.py", "src/data/d.py")]
    assert found[0].severity == "high"


@pytest.mark.atc("ATC-17")
def test_existing_edge_not_reported() -> None:
    edges = {("src/api/a.py", "src/data/d.py")}
    assert EVAL.violations(CLOSED, graph(edges), CONFIG) != set()
    assert EVAL.new_violations(CLOSED, graph(edges), graph(edges), CONFIG) == []


def test_allowed_edge_from_closed_layer_ok() -> None:
    head = graph({("src/api/a.py", "src/services/s.py")})
    assert EVAL.violations(CLOSED, head, CONFIG) == set()


def test_same_layer_edge_never_violates() -> None:
    ps = policy(LAYERS, allows=(("api", "service"),), denies=(deny("api", "api"),))
    head = graph({("src/api/a.py", "src/api/b.py")})
    assert EVAL.violations(ps, head, CONFIG) == set()


def test_unlayered_file_ignored() -> None:
    head = graph({("src/api/a.py", "tools/t.py"), ("tools/t.py", "src/data/d.py")})
    assert EVAL.violations(CLOSED, head, CONFIG) == set()


@pytest.mark.atc("ATC-18")
def test_deny_beats_allow() -> None:
    ps = policy(
        LAYERS, allows=(("api", "data"),), denies=(deny("api", "data", severity="critical"),)
    )
    found = EVAL.violations(ps, graph({("src/api/a.py", "src/data/d.py")}), CONFIG)
    assert {(v.rule_id, v.severity) for v in found} == {("deny:api->data", "critical")}


def test_deny_without_severity_uses_config_default() -> None:
    ps = policy(LAYERS, denies=(deny("api", "data"),))
    cfg = Config(default_deny_severity="medium")
    found = EVAL.violations(ps, graph({("src/api/a.py", "src/data/d.py")}), cfg)
    assert {v.severity for v in found} == {"medium"}


def test_package_deny() -> None:
    ps = policy(LAYERS, denies=(deny("api", "pg", package=True, severity="high"),))
    head = DependencyGraph.from_edges(
        {"src/api/a.py", "src/data/d.py"},
        {
            ("src/api/a.py", "package:pg"),
            ("src/data/d.py", "package:pg"),
            ("src/api/a.py", "package:pgx"),
        },
    )
    found = EVAL.violations(ps, head, CONFIG)
    assert {v.identity() for v in found} == {("package:api->pg", "src/api/a.py", "package:pg")}


def test_closed_layer_ignores_packages() -> None:
    head = DependencyGraph.from_edges({"src/api/a.py"}, {("src/api/a.py", "package:os")})
    assert EVAL.violations(CLOSED, head, CONFIG) == set()


def test_violation_line_from_graph() -> None:
    head = DependencyGraph(
        frozenset({"src/api/a.py", "src/data/d.py"}),
        frozenset({("src/api/a.py", "src/data/d.py")}),
        {("src/api/a.py", "src/data/d.py"): 7},
    )
    (found,) = EVAL.violations(CLOSED, head, CONFIG)
    assert found.line == 7


def test_new_violations_sorted_by_severity_then_source() -> None:
    ps = policy(
        LAYERS,
        denies=(deny("api", "data", severity="low"), deny("service", "data", severity="critical")),
    )
    head = graph(
        {
            ("src/api/z.py", "src/data/d.py"),
            ("src/services/s.py", "src/data/d.py"),
            ("src/api/a.py", "src/data/d.py"),
        }
    )
    found = EVAL.new_violations(ps, graph(set(), extra=tuple(head.files)), head, CONFIG)
    assert [(v.severity, v.source) for v in found] == [
        ("critical", "src/services/s.py"),
        ("low", "src/api/a.py"),
        ("low", "src/api/z.py"),
    ]


# --- transitive deny (D-094) -------------------------------------------------------------------


TRANS = policy(LAYERS, denies=(deny("api", "data", transitive=True),))


@pytest.mark.atc("ATC-19")
def test_transitive_deny_new_path_flagged() -> None:
    base = graph({("src/api/a.py", "src/services/s.py")}, extra=("src/data/d.py",))
    head = graph({("src/api/a.py", "src/services/s.py"), ("src/services/s.py", "src/data/d.py")})
    found = EVAL.new_violations(TRANS, base, head, CONFIG)
    assert rules(found) == [("deny:api->>data", "src/services/s.py", "src/data/d.py")]
    assert "src/api/a.py" in found[0].message


def test_transitive_deny_existing_path_not_flagged() -> None:
    edges = {("src/api/a.py", "src/services/s.py"), ("src/services/s.py", "src/data/d.py")}
    head = graph(
        edges | {("src/services/s.py", "src/services/t.py"), ("src/services/t.py", "src/data/d.py")}
    )
    assert (
        EVAL.new_violations(TRANS, graph(edges, extra=("src/services/t.py",)), head, CONFIG) == []
    )


def test_transitive_deny_new_pair_beside_old_path_flagged() -> None:
    old = {("src/api/a.py", "src/services/s.py"), ("src/services/s.py", "src/data/d.py")}
    head = graph(
        old | {("src/api/b.py", "src/services/t.py"), ("src/services/t.py", "src/data/d.py")}
    )
    base = graph(old | {("src/api/b.py", "src/services/t.py")})
    found = EVAL.new_violations(TRANS, base, head, CONFIG)
    assert rules(found) == [("deny:api->>data", "src/services/t.py", "src/data/d.py")]
    assert "src/api/b.py" in found[0].message


def test_transitive_deny_direct_new_edge_flagged() -> None:
    base = graph(set(), extra=("src/api/a.py", "src/data/d.py"))
    head = graph({("src/api/a.py", "src/data/d.py")})
    assert rules(EVAL.new_violations(TRANS, base, head, CONFIG)) == [
        ("deny:api->>data", "src/api/a.py", "src/data/d.py")
    ]


# --- built-in rules (D-122) ----------------------------------------------------------------------


@pytest.mark.atc("ATC-20")
def test_builtin_cycle_only_when_component_cycle_is_new() -> None:
    no_policy = policy({})
    base = graph({("a/x.py", "b/y.py")})
    head = graph({("a/x.py", "b/y.py"), ("b/y.py", "a/z.py")})
    found = EVAL.new_violations(no_policy, base, head, CONFIG)
    assert [(v.rule_id, v.severity, v.target) for v in found] == [("builtin:cycle", "high", "a,b")]
    assert EVAL.new_violations(no_policy, head, head, CONFIG) == []


def test_barrel_file_edges_ignored_for_cycles() -> None:
    head = graph(
        {
            ("pkg/__init__.py", "pkg/sub/m.py"),
            ("pkg/sub/m.py", "pkg/util.py"),
            ("web/index.ts", "web/a/b.ts"),
            ("web/a/b.ts", "web/c.ts"),
        }
    )
    assert EVAL.violations(policy({}), head, CONFIG) == set()


def test_cycle_detection_terminates_with_self_import_and_three_file_cycle() -> None:
    head = graph(
        {("a/x.py", "a/x.py"), ("a/x.py", "b/y.py"), ("b/y.py", "c/z.py"), ("c/z.py", "a/x.py")}
    )
    found = EVAL.violations(TRANS, head, CONFIG)
    assert {v.target for v in found if v.rule_id == "builtin:cycle"} == {"a,b,c"}


def test_builtin_coupling_only_when_threshold_newly_crossed() -> None:
    cfg = Config(max_fan_in=2, max_fan_out=2)
    base_edges = {("m.py", "a.py"), ("m.py", "b.py")}
    head = graph(base_edges | {("m.py", "c.py")})
    found = EVAL.new_violations(policy({}), graph(base_edges, extra=("c.py",)), head, cfg)
    assert [(v.rule_id, v.source, v.target, v.severity) for v in found] == [
        ("builtin:coupling", "m.py", "fan_out", "medium")
    ]
    assert EVAL.new_violations(policy({}), head, head, cfg) == []


def test_shrunk_or_split_cycle_is_not_new() -> None:
    base = graph({("a/x.py", "b/y.py"), ("b/y.py", "a/x.py"), ("b/y.py", "c/z.py"),
                  ("c/z.py", "a/x.py")})  # fmt: skip
    head = graph({("a/x.py", "b/y.py"), ("b/y.py", "a/x.py"), ("c/z.py", "a/x.py")})
    assert EVAL.new_violations(policy({}), base, head, CONFIG) == []


def test_grown_cycle_is_new() -> None:
    base = graph({("a/x.py", "b/y.py"), ("b/y.py", "a/x.py")}, extra=("c/z.py",))
    head = graph({("a/x.py", "b/y.py"), ("b/y.py", "c/z.py"), ("c/z.py", "a/x.py")})
    assert [v.target for v in EVAL.new_violations(policy({}), base, head, CONFIG)] == ["a,b,c"]
