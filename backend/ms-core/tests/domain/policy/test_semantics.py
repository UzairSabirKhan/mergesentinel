"""Policy set and semantic checks E002–E004 (Spec 01 §5.3; D-094, D-182, D-246)."""

from ms_core.domain.policy.ast import DenyRule
from ms_core.domain.policy.parser import parse_apl
from ms_core.domain.policy.policy_set import build_policy_set
from tests.domain.policy.test_parser import MOCKUP_M8

P = "policies/architecture.apl"


def build(*files: tuple[str, str], default: str = "high"):
    return build_policy_set([parse_apl(text, path) for path, text in files], default)


def test_mockup_m8_reports_exactly_E001_E002_E003() -> None:
    ps = build((P, MOCKUP_M8))
    assert [(i.code, i.line) for i in ps.issues] == [("E002", 12), ("E003", 13), ("E001", 14)]


def test_conflict_E002_points_to_other_line() -> None:
    ps = build((P, MOCKUP_M8))
    (conflict,) = [i for i in ps.issues if i.code == "E002"]
    assert conflict.line == 12
    assert conflict.message == (
        "conflicting rules — allow and deny both declared for edge -> data (see line 11)"
    )


def test_conflict_drops_the_allow_even_when_allow_comes_first() -> None:
    text = 'layer a = "a/**"\nlayer b = "b/**"\nallow a -> b\ndeny a -> b\n'
    ps = build((P, text))
    assert [(i.code, i.line) for i in ps.issues] == [("E002", 4)]
    assert ps.allows == frozenset()
    assert [(d.source, d.target) for d in ps.denies] == [("a", "b")]


def test_undeclared_layer_E003() -> None:
    ps = build((P, MOCKUP_M8))
    (undeclared,) = [i for i in ps.issues if i.code == "E003"]
    assert (undeclared.line, undeclared.message) == (13, "undeclared layer 'cache'")
    assert all(d.source != "cache" for d in ps.denies)


def test_duplicate_layer_across_files_E004() -> None:
    base = ("policies/base.apl", '# base\n\nlayer api = "src/api/**"\n')
    extra = ("policies/extra.apl", 'layer api = "lib/api/**"\nlayer web = "web/**"\n')
    ps = build(base, extra)
    assert [(i.code, i.line, i.file) for i in ps.issues] == [("E004", 1, "policies/extra.apl")]
    assert ps.issues[0].message == "duplicate layer 'api' (also declared in policies/base.apl:3)"
    assert ps.layers["api"].patterns == ("src/api/**",)
    assert ps.layer_order == ("api", "web")


def test_conflict_across_files_names_the_file() -> None:
    a = ("policies/a.apl", 'layer x = "x/**"\nlayer y = "y/**"\ndeny x -> y\n')
    b = ("policies/b.apl", "allow x -> y\n")
    (issue,) = build(a, b).issues
    assert issue.code == "E002"
    assert issue.message.endswith("(see policies/a.apl:3)")


def test_default_severity_applied() -> None:
    text = 'layer a = "a/**"\nlayer b = "b/**"\ndeny a -> b\ndeny b -> a severity low\n'
    ps = build((P, text), default="medium")
    assert [(d.source, d.severity) for d in ps.denies] == [("a", "medium"), ("b", "low")]


def test_package_deny_needs_declared_source_only() -> None:
    ps = build((P, 'layer a = "a/**"\ndeny a -> package "pg"\n'))
    assert ps.issues == ()
    assert ps.denies == (DenyRule("a", "pg", True, False, "high", 2, P),)


def test_valid_policy_has_no_issues_and_keeps_allows() -> None:
    text = 'layer a = "a/**"\nlayer b = "b/**"\nallow a -> b\n'
    ps = build((P, text))
    assert ps.issues == ()
    assert ps.allows == frozenset({("a", "b")})
    assert ps.closed_layers() == frozenset({"a"})


import pytest  # noqa: E402

from ms_core.domain.architecture.graph import DependencyGraph  # noqa: E402
from ms_core.domain.config import Config  # noqa: E402
from ms_core.domain.policy.evaluator import PolicyEvaluator  # noqa: E402


@pytest.mark.parametrize("arrow", ["->>", "->"])
def test_self_deny_is_e005(arrow: str) -> None:
    # Plan 03 Task 1: a deny from a layer to itself can only be a mistake, because dependencies
    # inside a layer are always allowed (D-094). The rule is dropped.
    ps = build((P, f'layer a = "src/a/**"\ndeny a {arrow} a\n'))
    assert [(i.code, i.line, i.message) for i in ps.issues] == [
        ("E005", 2, "layer 'a' cannot deny itself: dependencies inside a layer are always allowed")
    ]
    graph = DependencyGraph(
        frozenset({"src/a/x.py", "src/a/y.py"}), frozenset({("src/a/x.py", "src/a/y.py")})
    )
    empty = DependencyGraph(frozenset({"src/a/x.py", "src/a/y.py"}), frozenset())
    assert PolicyEvaluator().new_violations(ps, empty, graph, Config()) == []
