"""PolicySet (CD-3): every policy file listed in ms-config.yaml forms one namespace (D-246)."""

from dataclasses import dataclass, replace

from ms_core.domain.policy.ast import AllowRule, DenyRule, LayerDecl, PolicyFile
from ms_core.domain.policy.errors import PolicyIssue


@dataclass(frozen=True)
class PolicySet:
    layers: dict[str, LayerDecl]
    allows: frozenset[tuple[str, str]]
    denies: tuple[DenyRule, ...]
    issues: tuple[PolicyIssue, ...]
    layer_order: tuple[str, ...]

    def closed_layers(self) -> frozenset[str]:
        """A layer with at least one ``allow`` rule is closed (D-063)."""
        return frozenset(source for source, _ in self.allows)


def _where(rule_file: str, rule_line: int, other_file: str, other_line: int) -> str:
    return f"line {other_line}" if rule_file == other_file else f"{other_file}:{other_line}"


def build_policy_set(files: list[PolicyFile], default_deny_severity: str) -> PolicySet:
    """Merge policy files into one namespace and run the semantic checks (D-094, D-246).

    E002 conflicting allow/deny (reported on the later line; the allow is dropped, because deny
    beats allow), E003 undeclared layer, E004 duplicate layer (the first declaration is kept),
    E005 a deny from a layer to itself, direct or transitive (dependencies inside a layer are
    always allowed, D-094, so the rule can only be a mistake; it is dropped).
    Statements with an issue are left out, so evaluation uses only error-free statements.
    """
    issues: list[PolicyIssue] = [issue for f in files for issue in f.issues]
    layers: dict[str, LayerDecl] = {}
    rules: list[AllowRule | DenyRule] = []
    for policy_file in files:
        for statement in policy_file.statements:
            if not isinstance(statement, LayerDecl):
                rules.append(statement)
                continue
            first = layers.get(statement.name)
            if first is not None:
                where = f"{first.file}:{first.line}"
                message = f"duplicate layer '{statement.name}' (also declared in {where})"
                issues.append(PolicyIssue("E004", statement.line, message, statement.file))
            else:
                layers[statement.name] = statement

    declared: list[AllowRule | DenyRule] = []
    for rule in rules:
        names = [rule.source]
        if not (isinstance(rule, DenyRule) and rule.target_is_package):
            names.append(rule.target)
        missing = next((n for n in names if n not in layers), None)
        if missing is not None:
            message = f"undeclared layer '{missing}'"
            issues.append(PolicyIssue("E003", rule.line, message, rule.file))
        elif (
            isinstance(rule, DenyRule) and not rule.target_is_package and rule.source == rule.target
        ):
            message = (
                f"layer '{rule.source}' cannot deny itself: "
                "dependencies inside a layer are always allowed"
            )
            issues.append(PolicyIssue("E005", rule.line, message, rule.file))
        else:
            declared.append(rule)

    allows: dict[tuple[str, str], AllowRule] = {}
    denies: dict[tuple[str, str], DenyRule] = {}
    for rule in declared:
        if isinstance(rule, AllowRule):
            allows.setdefault((rule.source, rule.target), rule)
        elif not rule.transitive and not rule.target_is_package:
            denies.setdefault((rule.source, rule.target), rule)
    file_order = {f.path: i for i, f in enumerate(files)}

    def position(rule: AllowRule | DenyRule) -> tuple[int, int]:
        return (file_order.get(rule.file, len(file_order)), rule.line)

    for pair in sorted(set(allows) & set(denies)):
        allow, deny = allows.pop(pair), denies[pair]
        earlier, later = sorted((allow, deny), key=position)
        message = (
            f"conflicting rules — allow and deny both declared for {pair[0]} -> {pair[1]} "
            f"(see {_where(later.file, later.line, earlier.file, earlier.line)})"
        )
        issues.append(PolicyIssue("E002", later.line, message, later.file))

    final_denies = tuple(
        replace(rule, severity=rule.severity or default_deny_severity)
        for rule in declared
        if isinstance(rule, DenyRule)
    )
    issues.sort(key=lambda i: (file_order.get(i.file, len(file_order)), i.line, i.code))
    return PolicySet(
        layers=layers,
        allows=frozenset(allows),
        denies=final_denies,
        issues=tuple(issues),
        layer_order=tuple(layers),
    )
