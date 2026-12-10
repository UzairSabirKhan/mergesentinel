"""Custom rules: the rule contract, output checks and new findings (Plan 03 Task 10; FR12.11;
D-124, D-216, D-223; SDD CD-3/CD-5, AD-2, SQ-3; spec §6.5)."""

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

GOOD = 'RULE_ID = "NO_TODO"\n\ndef check(graph):\n    return []\n'


def test_validate_requires_rule_id_and_check() -> None:
    assert CustomRule("r.py", GOOD, 5).validate() is None
    assert "RULE_ID" in CustomRule("r.py", "def check(g):\n    return []\n", 5).validate()
    assert (
        "RULE_ID" in CustomRule("r.py", "RULE_ID = 3\ndef check(g):\n    return []\n", 5).validate()
    )
    assert "check" in CustomRule("r.py", 'RULE_ID = "X"\n', 5).validate()
    two = 'RULE_ID = "X"\ndef check(a, b):\n    return []\n'
    assert "check" in CustomRule("r.py", two, 5).validate()
    assert "syntax" in CustomRule("r.py", "def (:\n", 5).validate()


def test_annotated_rule_id_accepted() -> None:
    """Spec §6.5 writes the contract as ``RULE_ID: str`` (final review M2)."""
    rule = CustomRule("r.py", 'RULE_ID: str = "X"\nSEVERITY: str = "low"\n'
                      "def check(graph):\n    return []\n", 5)  # fmt: skip
    assert rule.validate() is None
    assert (rule.rule_id, rule.severity("high")) == ("X", "low")


def test_rule_id_and_severity() -> None:
    rule = CustomRule("r.py", GOOD + 'SEVERITY = "low"\n', 5)
    assert rule.rule_id == "NO_TODO"
    assert rule.severity("high") == "low"
    assert CustomRule("r.py", GOOD, 5).severity("medium") == "medium"
    assert CustomRule("r.py", GOOD + 'SEVERITY = "huge"\n', 5).severity("high") == "high"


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
