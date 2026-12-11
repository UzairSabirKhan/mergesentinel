"""Custom rules: the RuleBase contract, output checks and new findings (CON-18, FE-8, FR12.11;
D-012, D-124, D-216, D-223, D-236; SDD CD-3/CD-5, SQ-3; Spec 01 §7; pre-demo design §2)."""

import json

from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.policy.custom import (
    MAX_FINDINGS,
    MAX_OUTPUT_BYTES,
    CustomRule,
    Finding,
    RuleResult,
    graph_document,
    new_violations,
    parse_output,
)

GOOD = (
    "import re\n"
    "from ms_core.rules import RuleBase, finding\n\n"
    "class NoTodo(RuleBase):\n"
    '    rule_id = "NO_TODO"\n'
    '    severity = "low"\n\n'
    "    def check(self, graph):\n"
    '        files = [f for f in graph["files"] if re.search("x", f)]\n'
    '        return [finding("file", f, "todo", file=f) for f in files]\n'
)


def rule(source: str) -> CustomRule:
    return CustomRule("rules/r.py", source, 5)


def error(source: str) -> str:
    problem = rule(source).validate()
    assert problem is not None, source
    return problem


def test_valid_rulebase_rule() -> None:
    """CON-18 / FE-8: a RuleBase subclass, checked with ast before it runs (Uzair, 2026-12-11)."""
    assert rule(GOOD).validate() is None
    assert (rule(GOOD).rule_id, rule(GOOD).severity("high")) == ("NO_TODO", "low")


def test_rule_shape() -> None:
    assert "syntax" in error("class (:\n")
    assert "RuleBase" in error("def check(graph):\n    return []\n")
    other = "class Other(RuleBase):\n    rule_id = 'B'\n\n"
    other += "    def check(self, graph):\n        return []\n"
    two = GOOD + "\n" + other
    assert "one RuleBase subclass" in error(two)
    assert "rule_id" in error(GOOD.replace('rule_id = "NO_TODO"', "rule_id = 3"))
    assert "rule_id" in error(GOOD.replace('rule_id = "NO_TODO"', 'rule_id = ""'))
    assert "check(self, graph)" in error(GOOD.replace("def check(self, graph)", "def check(self)"))


def test_annotated_attributes_accepted() -> None:
    annotated = GOOD.replace('rule_id = "NO_TODO"', 'rule_id: str = "NO_TODO"')
    assert rule(annotated).validate() is None and rule(annotated).rule_id == "NO_TODO"
    assert rule(GOOD.replace('severity = "low"', 'severity = "huge"')).severity("high") == "high"


def test_imports_outside_the_allow_list_rejected() -> None:
    """Spec 01 §7 (ACCEPTED, CON-18): ms_core.rules, re, fnmatch, collections, itertools, math."""
    for allowed in ("import fnmatch", "import collections.abc", "from itertools import chain",
                    "import math as m", "from collections import Counter"):  # fmt: skip
        assert rule(allowed + "\n" + GOOD).validate() is None, allowed
    banned_imports = (
        "import os", "import subprocess", "from pathlib import Path",
        "import ms_core.adapters.git_cli", "from . import helper", "import re, socket",
    )  # fmt: skip
    for banned in banned_imports:
        assert "not allowed" in error(banned + "\n" + GOOD), banned


def test_escape_hatches_rejected() -> None:
    """Hardening beyond the import list: names and attributes that reach the interpreter without
    an import. Still hygiene, not a sandbox (Chapter 3, D-012, CON-18)."""
    body = GOOD.replace("return [finding", "x = {}\n        return [finding")
    snippets = [
        "open('/etc/passwd')",
        "__import__('os')",
        "eval('1')",
        "exec('1')",
        "getattr(graph, 'x')",
        "().__class__",
        "graph.__dict__",
        "globals()",
        "__builtins__",
        "vars()",
        "compile('1', 'f', 'exec')",
        "breakpoint()",
    ]
    for snippet in snippets:
        source = body.replace("x = {}", f"x = {snippet}")
        assert "not allowed" in error(source), snippet


def test_modules_expose_only_their_own_api() -> None:
    """Allowed modules re-export others (fnmatch.os, re.enum.sys): only each module's own
    functions and constants may be imported or used, and a module may not be passed around as a
    value (pre-demo review #1). Still hygiene, not a sandbox."""
    body = GOOD.replace("return [finding", "x = {}\n        return [finding")
    bypasses = [
        ("import fnmatch\n", "fnmatch.os.system('id')"),
        ("from fnmatch import os\n", "os.system('id')"),
        ("", "re.enum.sys.modules"),
        ("import fnmatch\n", "[fnmatch][0].os"),
        ("import collections\n", "collections.abc.sys"),
        ("import ms_core.rules\n", "ms_core.adapters"),
    ]
    for imports, snippet in bypasses:
        source = imports + body.replace("x = {}", f"x = {snippet}")
        assert "not allowed" in error(source), snippet
    fine = [
        ("import fnmatch\n", "fnmatch.fnmatch('a.py', '*.py')"),
        ("from itertools import chain\n", "list(chain([1], [2]))"),
        ("import collections.abc\n", "collections.abc.Mapping"),
        ("import ms_core.rules\n", "ms_core.rules.finding"),
        ("import math as m\n", "m.sqrt(4)"),
        ("", "re.compile('x').search('x')"),
    ]
    for imports, snippet in fine:
        source = imports + body.replace("x = {}", f"x = {snippet}")
        assert rule(source).validate() is None, snippet


def test_match_patterns_cannot_reach_private_attributes() -> None:
    source = GOOD.replace(
        "return [finding",
        "match self.check:\n"
        "            case object(__func__=object(__globals__=g)):\n"
        "                pass\n"
        "        return [finding",
    )
    assert "not allowed" in error(source)


def _finding(kind: str = "file", value: object = "a.py", line: object = 1, **extra) -> dict:
    return {"subject": {"kind": kind, "value": value}, "message": "m", "file": "a.py",
            "line": line, **extra}  # fmt: skip


def _out(base: list, head: list) -> bytes:
    return json.dumps({"base": base, "head": head}).encode()


def test_parse_output_completed() -> None:
    result = parse_output(_out([], [_finding("edge", ["a.py", "b.py"]),
                                    _finding("modules", ["b", "a"], None)]))  # fmt: skip
    assert result.status == "completed" and result.error is None
    assert result.head[0] == Finding("edge", ("a.py", "b.py"), "m", "a.py", 1)
    assert result.head[1].value == ("a", "b")  # modules are compared as sorted lists


def test_parse_output_limits() -> None:
    assert MAX_FINDINGS == 1000 and MAX_OUTPUT_BYTES == 1024 * 1024
    many = parse_output(_out([], [_finding(value=f"f{i}.py") for i in range(1001)]))
    assert many.status == "failed" and "1,000" in many.error
    big = parse_output(_out([], [{**_finding(), "message": "x" * MAX_OUTPUT_BYTES}]))
    assert big.status == "failed" and big.error == "output larger than 1 MiB"
    bad = parse_output(b"garbage")
    assert bad.status == "failed" and bad.error == "output is not valid JSON"


def test_parse_output_schema() -> None:
    for broken in (
        {"base": []},
        {"base": [], "head": {}},
        {"base": [], "head": [_finding("planet")]},
        {"base": [], "head": [_finding(line=True)]},
        {"base": [], "head": [_finding("edge", ["a.py"])]},
        {"base": [], "head": [{**_finding(), "message": 3}]},
    ):
        result = parse_output(json.dumps(broken).encode())
        assert result.status == "failed", broken
        assert result.base == () and result.head == ()


def test_new_findings_by_subject_not_line() -> None:
    base = (Finding("file", "a.py", "m", "a.py", 3),)
    head = (
        Finding("file", "a.py", "m", "a.py", 10),  # same subject, moved line: not new
        Finding("edge", ("a.py", "b.py"), "bad edge", "a.py", 2),
        Finding("edge", ("a.py", "b.py"), "bad edge", "a.py", 9),  # same subject twice: once
    )
    found = new_violations("NO_TODO", "medium", RuleResult("completed", base, head, None))
    assert [(v.rule_id, v.source, v.target, v.severity, v.line, v.message, v.suggested_fix)
            for v in found] == [("custom:NO_TODO", "a.py", "edge:a.py -> b.py", "medium", 2,
                                 "bad edge", "")]  # fmt: skip
    assert new_violations("X", "high", RuleResult("timed_out", (), head, "t")) == []


def test_graph_document() -> None:
    graph = DependencyGraph.from_edges(["b.py", "a.py"], [("b.py", "a.py"), ("a.py", "package:x")])
    assert graph_document(graph, {"b.py": "api"}) == {
        "files": ["a.py", "b.py"],
        "edges": [["a.py", "package:x"], ["b.py", "a.py"]],
        "layers": {"b.py": "api"},
    }
