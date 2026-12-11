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
    status: str  # "completed" | "timed_out" | "failed" | "not_run" (CLI without opt-in)
    base: tuple[Finding, ...]
    head: tuple[Finding, ...]
    error: str | None

    @classmethod
    def failed(cls, error: str) -> RuleResult:
        return cls("failed", (), (), error)


# Spec 01 §7 (ACCEPTED, CON-18): the only modules a rule file may import, each with the names a
# rule may import from it or use on it (None: any public name; math holds no modules). Allowed
# modules re-export others (fnmatch.os, re.enum.sys), so names are listed, not inherited.
MODULE_API: dict[str, frozenset[str] | None] = {
    "ms_core.rules": frozenset({"RuleBase", "finding", "SUBJECT_KINDS"}),
    "re": frozenset(
        {
            "compile",
            "search",
            "match",
            "fullmatch",
            "split",
            "findall",
            "finditer",
            "sub",
            "subn",
            "escape",
            "error",
            "PatternError",
            "Pattern",
            "Match",
            "NOFLAG",
            "IGNORECASE",
            "I",
            "MULTILINE",
            "M",
            "DOTALL",
            "S",
            "VERBOSE",
            "X",
            "ASCII",
            "A",
        }
    ),
    "fnmatch": frozenset({"fnmatch", "fnmatchcase", "filter", "filterfalse", "translate"}),
    "collections": frozenset(
        {
            "Counter",
            "defaultdict",
            "deque",
            "OrderedDict",
            "namedtuple",
            "ChainMap",
        }
    ),
    "collections.abc": frozenset(
        {
            "Iterable",
            "Iterator",
            "Mapping",
            "MutableMapping",
            "Sequence",
            "MutableSequence",
            "Set",
            "MutableSet",
            "Collection",
            "Container",
            "Hashable",
            "Sized",
        }
    ),
    "itertools": frozenset(
        {
            "accumulate",
            "batched",
            "chain",
            "combinations",
            "combinations_with_replacement",
            "compress",
            "count",
            "cycle",
            "dropwhile",
            "filterfalse",
            "groupby",
            "islice",
            "pairwise",
            "permutations",
            "product",
            "repeat",
            "starmap",
            "takewhile",
            "tee",
            "zip_longest",
        }
    ),
    "math": None,
}
ALLOWED_IMPORTS = tuple(MODULE_API)
_PACKAGES = frozenset({"ms_core"})  # parents of an allowed module, usable only to reach it
# Hardening beyond Spec 01 (Uzair, 2026-12-11): builtins that reach the interpreter or the file
# system without an import.
BANNED_NAMES = frozenset({
    "__import__", "eval", "exec", "compile", "open", "getattr", "setattr", "delattr", "globals",
    "locals", "vars", "breakpoint", "input", "exit", "quit", "help", "memoryview",
})  # fmt: skip


def _is_rulebase(base: ast.expr) -> bool:
    return (isinstance(base, ast.Name) and base.id == "RuleBase") or (
        isinstance(base, ast.Attribute) and base.attr == "RuleBase"
    )


def _string_attribute(cls: ast.ClassDef, name: str) -> str | None:
    for node in cls.body:
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, ast.AnnAssign) else [])  # fmt: skip
        if (
            any(isinstance(t, ast.Name) and t.id == name for t in targets)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            return node.value.value
    return None


def _allowed_name(module: str, name: str) -> bool:
    if name.startswith("_"):
        return False
    api = MODULE_API.get(module, frozenset())
    return api is None or name in api


def _bindings(module: ast.Module) -> tuple[dict[str, str], str | None]:
    """Local names bound to modules by imports, and the first import problem."""
    allowed = ", ".join(ALLOWED_IMPORTS)
    bound: dict[str, str] = {}
    for node in ast.walk(module):
        where = f"line {getattr(node, 'lineno', '?')}"
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in MODULE_API:
                    return (
                        bound,
                        f"{where}: import of '{alias.name}' is not allowed (allowed: {allowed})",
                    )
                if alias.asname:
                    bound[alias.asname] = alias.name
                else:
                    top = alias.name.split(".")[0]
                    bound[top] = top
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                return bound, f"{where}: relative imports are not allowed"
            source = node.module or ""
            if source not in MODULE_API:
                return bound, f"{where}: import of '{source}' is not allowed (allowed: {allowed})"
            for alias in node.names:
                if f"{source}.{alias.name}" in MODULE_API:
                    bound[alias.asname or alias.name] = f"{source}.{alias.name}"
                elif not _allowed_name(source, alias.name):
                    return (
                        bound,
                        f"{where}: importing '{alias.name}' from '{source}' is not allowed",
                    )
    return bound, None


def _module_path(node: ast.expr, bound: dict[str, str]) -> str | None:
    """The module an expression names (``fnmatch``, ``collections.abc``), if it names one."""
    if isinstance(node, ast.Name):
        return bound.get(node.id)
    if isinstance(node, ast.Attribute):
        parent = _module_path(node.value, bound)
        full = f"{parent}.{node.attr}" if parent else None
        return full if full in MODULE_API or full in _PACKAGES else None
    return None


def _hygiene(module: ast.Module) -> str | None:
    """The first disallowed import, module use, banned name or private attribute."""
    bound, problem = _bindings(module)
    if problem is not None:
        return problem
    used_as_base = {id(n.value) for n in ast.walk(module) if isinstance(n, ast.Attribute)}
    for node in ast.walk(module):
        where = f"line {getattr(node, 'lineno', '?')}"
        if isinstance(node, ast.Name) and (node.id in BANNED_NAMES or node.id.startswith("__")):
            return f"{where}: the name '{node.id}' is not allowed in a custom rule"
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            return f"{where}: the attribute '{node.attr}' is not allowed in a custom rule"
        if isinstance(node, ast.MatchClass) and any(a.startswith("_") for a in node.kwd_attrs):
            return f"{where}: private attributes are not allowed in match patterns"
        if isinstance(node, ast.Attribute):
            parent = _module_path(node.value, bound)
            if parent is not None:
                full = f"{parent}.{node.attr}"
                if full not in MODULE_API and not _allowed_name(parent, node.attr):
                    return f"{where}: '{full}' is not allowed in a custom rule"
        names_module = (
            isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in bound
        ) or (isinstance(node, ast.Attribute) and _module_path(node, bound) is not None)
        if names_module and id(node) not in used_as_base:
            return f"{where}: using a module as a value is not allowed (write module.name)"
    return None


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

    def _rule_classes(self) -> list[ast.ClassDef]:
        module = self._module()
        return [
            node for node in (module.body if module else [])
            if isinstance(node, ast.ClassDef) and any(_is_rulebase(b) for b in node.bases)
        ]  # fmt: skip

    def validate(self) -> str | None:
        """None when the file is a valid RuleBase rule (CON-18, FE-8, Spec 01 §7); otherwise
        the reason. A pre-check with ``ast``, not a security boundary (Chapter 3)."""
        module = self._module()
        if module is None:
            return "syntax error: the rule file does not parse"
        problem = _hygiene(module)
        if problem is not None:
            return problem
        classes = self._rule_classes()
        if not classes:
            return "the rule file must define a subclass of RuleBase (from ms_core.rules)"
        if len(classes) > 1:
            return "a rule file must define exactly one RuleBase subclass"
        cls = classes[0]
        if not _string_attribute(cls, "rule_id"):
            return f"{cls.name}.rule_id must be assigned a non-empty string literal"
        for node in cls.body:
            if isinstance(node, ast.FunctionDef) and node.name == "check":
                args = node.args
                if len(args.posonlyargs) + len(args.args) == 2 and not (
                    args.vararg or args.kwarg or args.kwonlyargs
                ):
                    return None
        return f"{cls.name} must define check(self, graph)"

    @property
    def rule_id(self) -> str | None:
        classes = self._rule_classes()
        return _string_attribute(classes[0], "rule_id") if len(classes) == 1 else None

    def severity(self, default: str) -> str:
        """``severity`` when it is a known severity literal, else the configured default."""
        classes = self._rule_classes()
        value = _string_attribute(classes[0], "severity") if len(classes) == 1 else None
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
