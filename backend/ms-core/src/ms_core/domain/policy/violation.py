"""Violation record (CD-3): identity is (rule, source, target) (D-096, D-236)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Violation:
    rule_id: str
    source: str
    target: str
    severity: str
    line: int | None
    message: str
    suggested_fix: str

    def identity(self) -> tuple[str, str, str]:
        """(rule, source, target); for cycles the target lists the components (D-236)."""
        return (self.rule_id, self.source, self.target)
