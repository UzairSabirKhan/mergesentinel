"""Custom rules (FR12.11; D-124, D-216, D-223; SDD CD-3/CD-5, AD-2, SQ-3; Plan 03 spec §6.5).

A custom rule is a Python file listed under ``custom_rules`` in ``ms-config.yaml``. It assigns
``RULE_ID`` (a string literal), optionally ``SEVERITY``, and defines ``check(graph)`` returning
findings. It runs once for the base graph and once for the head graph through CustomRulePort; a
head finding whose subject is absent from the base becomes a Violation. ``validate`` is an
``ast`` pre-check, not a security boundary (SDD AD-2).
"""

import ast
import json
from dataclasses import dataclass

from ms_core.domain.architecture.graph import DependencyGraph
from ms_core.domain.policy.violation import Violation

MAX_FINDINGS = 1000  # per revision
MAX_OUTPUT_BYTES = 1024 * 1024
KINDS = ("file", "edge", "layer", "modules", "key")
SEVERITIES = ("low", "medium", "high", "critical")

type Value = str | tuple[str, ...]


@dataclass(frozen=True)
class Finding:
    kind: str
    value: Value
    message: str
    file: str | None
    line: int | None

    @property
    def subject(self) -> tuple[str, Value]:
        return (self.kind, self.value)


@dataclass(frozen=True)
class RuleResult:
    status: str  # "completed" | "timed_out" | "failed"
    base: tuple[Finding, ...]
    head: tuple[Finding, ...]
    error: str | None

    @classmethod
    def failed(cls, error: str) -> RuleResult:
        return cls("failed", (), (), error)


@dataclass(frozen=True)
class CustomRule:
    path: str
    source: str
    timeout_s: int

    def _module(self) -> ast.Module | None:
        try:
            return ast.parse(self.source, self.path)
        except SyntaxError, ValueError:
            return None

    def _literal(self, name: str) -> str | None:
        module = self._module()
        for node in module.body if module else ():
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign):  # RULE_ID: str = "X" (spec §6.5's form)
                targets = [node.target]
            else:
                continue
            if (
                any(isinstance(t, ast.Name) and t.id == name for t in targets)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                return node.value.value
        return None

    def validate(self) -> str | None:
        """None when the file parses, assigns ``RULE_ID`` a string literal and defines
        ``check`` with one parameter; otherwise the reason. Nothing else is judged."""
        module = self._module()
        if module is None:
            return "syntax error: the rule file does not parse"
        if not self._literal("RULE_ID"):
            return "RULE_ID must be assigned a non-empty string literal"
        for node in module.body:
            if isinstance(node, ast.FunctionDef) and node.name == "check":
                args = node.args
                if len(args.posonlyargs) + len(args.args) == 1 and not (
                    args.vararg or args.kwarg or args.kwonlyargs
                ):
                    return None
        return "the rule must define check(graph) with exactly one parameter"

    @property
    def rule_id(self) -> str | None:
        return self._literal("RULE_ID")

    def severity(self, default: str) -> str:
        """``SEVERITY`` when it is a known severity literal, else the configured default."""
        value = self._literal("SEVERITY")
        return value if value in SEVERITIES else default


def _strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _finding(raw: object) -> Finding | str:
    """A checked finding, or what is wrong with it (spec §6.5 schema)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("subject"), dict):
        return "a finding must be an object with a subject object"
    kind, value = raw["subject"].get("kind"), raw["subject"].get("value")
    if kind not in KINDS:
        return f"subject kind must be one of {', '.join(KINDS)}"
    if kind == "edge":
        if not (_strings(value) and len(value) == 2):
            return "an edge subject value must be [source, target]"
        value = tuple(value)
    elif kind == "modules":
        if not _strings(value):
            return "a modules subject value must be a list of strings"
        value = tuple(sorted(value))
    elif not isinstance(value, str):
        return f"a {kind} subject value must be a string"
    message, file, line = raw.get("message"), raw.get("file"), raw.get("line")
    if not isinstance(message, str):
        return "message must be a string"
    if file is not None and not isinstance(file, str):
        return "file must be a string or null"
    if line is not None and (isinstance(line, bool) or not isinstance(line, int)):
        return "line must be an integer or null"
    return Finding(kind, value, message, file, line)


def parse_output(data: bytes) -> RuleResult:
    """The runner's ``{"base": [...], "head": [...]}`` output, checked; Failed with a reason
    when it is too large, not JSON, or off-schema."""
    if len(data) > MAX_OUTPUT_BYTES:
        return RuleResult.failed("output larger than 1 MiB")
    try:
        doc = json.loads(data)
    except ValueError:
        return RuleResult.failed("output is not valid JSON")
    if not isinstance(doc, dict):
        return RuleResult.failed("output must be an object with base and head lists")
    sides: dict[str, tuple[Finding, ...]] = {}
    for side in ("base", "head"):
        items = doc.get(side)
        if not isinstance(items, list):
            return RuleResult.failed(f"output has no {side} list")
        if len(items) > MAX_FINDINGS:
            return RuleResult.failed(f"more than 1,000 findings for {side}")
        found = []
        for index, raw in enumerate(items):
            finding = _finding(raw)
            if isinstance(finding, str):
                return RuleResult.failed(f"{side} finding {index}: {finding}")
            found.append(finding)
        sides[side] = tuple(found)
    return RuleResult("completed", sides["base"], sides["head"], None)


def render_value(kind: str, value: Value) -> str:
    if isinstance(value, str):
        return value
    return " -> ".join(value) if kind == "edge" else ", ".join(value)


def new_violations(rule_id: str, severity: str, result: RuleResult) -> list[Violation]:
    """Head findings whose subject (kind, value) the base lacks; the line plays no part, and a
    subject reported twice becomes one violation. No suggested fix (spec §6.5)."""
    if result.status != "completed":
        return []
    seen = {f.subject for f in result.base}
    found: list[Violation] = []
    ordered = sorted(result.head, key=lambda f: (f.kind, render_value(f.kind, f.value),
                                                 f.line if f.line is not None else -1))  # fmt: skip
    for finding in ordered:
        if finding.subject in seen:
            continue
        seen.add(finding.subject)
        subject = render_value(finding.kind, finding.value)
        found.append(
            Violation(
                rule_id=f"custom:{rule_id}",
                source=finding.file or subject,
                target=f"{finding.kind}:{subject}",
                severity=severity,
                line=finding.line,
                message=finding.message,
                suggested_fix="",
            )
        )
    return found


def graph_document(graph: DependencyGraph, layers: dict[str, str]) -> dict:
    """The ``graph`` a rule's ``check`` receives (spec §6.5), with every list sorted."""
    return {
        "files": sorted(graph.files),
        "edges": sorted([source, target] for source, target in graph.edges),
        "layers": dict(sorted(layers.items())),
    }


@dataclass(frozen=True)
class RuleOutcome:
    """One configured rule's run in one analysis; ``rule_id`` is None when it never ran."""

    path: str
    rule_id: str | None
    result: RuleResult
