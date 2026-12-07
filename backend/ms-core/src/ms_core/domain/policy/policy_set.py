"""PolicySet (CD-3): every policy file listed in ms-config.yaml forms one namespace (D-246)."""

from dataclasses import dataclass

from ms_core.domain.policy.ast import DenyRule, LayerDecl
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
