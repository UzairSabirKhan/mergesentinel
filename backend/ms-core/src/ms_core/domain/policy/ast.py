"""APL abstract syntax (CD-3): one statement per line (D-182)."""

from dataclasses import dataclass

from ms_core.domain.policy.errors import PolicyIssue


@dataclass(frozen=True)
class LayerDecl:
    name: str
    patterns: tuple[str, ...]
    line: int
    file: str = ""


@dataclass(frozen=True)
class AllowRule:
    source: str
    target: str
    line: int
    file: str = ""


@dataclass(frozen=True)
class DenyRule:
    source: str
    target: str  # a layer name, or the package name when target_is_package
    target_is_package: bool
    transitive: bool
    severity: str | None
    line: int
    file: str = ""


Statement = LayerDecl | AllowRule | DenyRule


@dataclass(frozen=True)
class PolicyFile:
    path: str
    statements: tuple[Statement, ...]
    issues: tuple[PolicyIssue, ...]
