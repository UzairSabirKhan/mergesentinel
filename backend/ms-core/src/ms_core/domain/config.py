"""ms-config.yaml loader (Spec 01 §4; FR12.12, FR12.13).

Errors never stop the load: each bad key is reported with its line and the default is kept
for that key, so every analysis that does not need it still runs.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import yaml
from yaml.nodes import MappingNode, Node

from ms_core.domain.policy.errors import PolicyIssue

SEVERITIES = ("low", "medium", "high", "critical")


@dataclass(frozen=True)
class Config:
    policies: tuple[str, ...] = ()
    default_deny_severity: str = "high"
    closed_layer_severity: str = "high"
    max_fan_in: int = 20
    max_fan_out: int = 15
    custom_rule_timeout_seconds: int = 10
    custom_rules: tuple[str, ...] = ()
    risk_bands: tuple[float, float, float] = (0.30, 0.60, 0.85)
    summaries_enabled: bool = False
    teams: dict[str, tuple[str, ...]] = field(default_factory=dict)


class _Loader:
    def __init__(self, path: str, loader: yaml.SafeLoader) -> None:
        self.path = path
        self.loader = loader
        self.issues: list[PolicyIssue] = []
        self.values: dict[str, Any] = {}

    def issue(self, node: Node, message: str) -> None:
        self.issues.append(PolicyIssue("C002", node.start_mark.line + 1, message, self.path))

    def value(self, node: Node) -> Any:
        return self.loader.construct_object(node, deep=True)

    def mapping(self, node: Node, where: str) -> list[tuple[str, Node, Node]] | None:
        if not isinstance(node, MappingNode):
            self.issue(node, f"'{where}' must be a mapping")
            return None
        out = []
        for key_node, value_node in node.value:
            key = self.value(key_node)
            out.append((str(key), key_node, value_node))
        return out

    def unknown(self, key_node: Node, where: str) -> None:
        self.issue(key_node, f"unknown key '{where}' (ignored)")

    def typed(self, node: Node, name: str, check: Callable[[Any], bool], expected: str) -> Any:
        value = self.value(node)
        if not check(value):
            self.issue(node, f"'{name}' must be {expected}, got {value!r}")
            return None
        return value


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def _is_number(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _is_str_list(v: Any) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) and x for x in v)


def _severity(v: Any) -> bool:
    return v in SEVERITIES


_SEVERITY_TEXT = "low, medium, high or critical"


def load_config(text: str | None, path: str = "ms-config.yaml") -> tuple[Config, list[PolicyIssue]]:
    """Parse ``ms-config.yaml``; ``None`` (no file) gives the defaults (FR12.12)."""
    if text is None:
        return Config(), []
    loader = yaml.SafeLoader(text)
    try:
        root = loader.get_single_node()
    except yaml.MarkedYAMLError as exc:
        # context_mark is where the unclosed construct began (e.g. '['); prefer it.
        mark = exc.context_mark or exc.problem_mark
        line = mark.line + 1 if mark else 1
        message = f"YAML syntax error: {exc.problem or exc}"
        return Config(), [PolicyIssue("C001", line, message, path)]
    finally:
        loader.dispose()
    if root is None:
        return Config(), []
    ctx = _Loader(path, loader)
    top = ctx.mapping(root, "ms-config.yaml")
    if top is None:
        return Config(), ctx.issues
    handlers = {
        "policies": _policies,
        "custom_rules": _custom_rules,
        "rules": _rules,
        "risk_bands": _risk_bands,
        "summaries": _summaries,
        "teams": _teams,
    }
    for key, key_node, value_node in top:
        handler = handlers.get(key)
        if handler is None:
            ctx.unknown(key_node, key)
        else:
            handler(ctx, value_node)
    config = replace(Config(), **ctx.values)
    ctx.issues.sort(key=lambda i: i.line)
    return config, ctx.issues


def _policies(ctx: _Loader, node: Node) -> None:
    value = ctx.typed(node, "policies", _is_str_list, "a list of file paths")
    if value is not None:
        ctx.values["policies"] = tuple(value)


def _custom_rules(ctx: _Loader, node: Node) -> None:
    value = ctx.typed(node, "custom_rules", _is_str_list, "a list of file paths")
    if value is not None:
        ctx.values["custom_rules"] = tuple(value)


def _rules(ctx: _Loader, node: Node) -> None:
    entries = ctx.mapping(node, "rules")
    for key, key_node, value_node in entries or []:
        if key in ("default_deny_severity", "closed_layer_severity"):
            value = ctx.typed(value_node, f"rules.{key}", _severity, _SEVERITY_TEXT)
            if value is not None:
                ctx.values[key] = value
        elif key == "custom_rule_timeout_seconds":
            value = ctx.typed(value_node, f"rules.{key}", _is_int, "a positive integer")
            if value is not None:
                ctx.values[key] = value
        elif key == "excessive_coupling":
            for sub, sub_key_node, sub_node in ctx.mapping(value_node, "excessive_coupling") or []:
                if sub in ("max_fan_in", "max_fan_out"):
                    value = ctx.typed(
                        sub_node, f"rules.excessive_coupling.{sub}", _is_int, "a positive integer"
                    )
                    if value is not None:
                        ctx.values[sub] = value
                else:
                    ctx.unknown(sub_key_node, f"rules.excessive_coupling.{sub}")
        else:
            ctx.unknown(key_node, f"rules.{key}")


def _risk_bands(ctx: _Loader, node: Node) -> None:
    bands = dict(zip(("medium", "high", "critical"), Config().risk_bands, strict=True))
    entries = ctx.mapping(node, "risk_bands")
    if entries is None:
        return
    ok = True
    for key, key_node, value_node in entries:
        if key not in bands:
            ctx.unknown(key_node, f"risk_bands.{key}")
            continue
        value = ctx.typed(value_node, f"risk_bands.{key}", _is_number, "a number")
        if value is None:
            ok = False
        else:
            bands[key] = float(value)
    medium, high, critical = bands["medium"], bands["high"], bands["critical"]
    if not 0 < medium < high < critical < 1:
        ctx.issue(node, "risk_bands must satisfy 0 < medium < high < critical < 1; defaults used")
        return
    if ok:
        ctx.values["risk_bands"] = (medium, high, critical)


def _summaries(ctx: _Loader, node: Node) -> None:
    for key, key_node, value_node in ctx.mapping(node, "summaries") or []:
        if key == "enabled":
            value = ctx.typed(
                value_node, "summaries.enabled", lambda v: isinstance(v, bool), "true or false"
            )
            if value is not None:
                ctx.values["summaries_enabled"] = value
        else:
            ctx.unknown(key_node, f"summaries.{key}")


def _teams(ctx: _Loader, node: Node) -> None:
    teams: dict[str, tuple[str, ...]] = {}
    for name, _, team_node in ctx.mapping(node, "teams") or []:
        for key, key_node, value_node in ctx.mapping(team_node, f"teams.{name}") or []:
            if key == "members":
                value = ctx.typed(
                    value_node,
                    f"teams.{name}.members",
                    _is_str_list,
                    "a list of GitHub logins and git emails",
                )
                if value is not None:
                    teams[name] = tuple(value)
            else:
                ctx.unknown(key_node, f"teams.{name}.{key}")
    ctx.values["teams"] = teams
