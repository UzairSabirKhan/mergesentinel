"""Issues reported with a file and line (config C-codes, APL E-codes, warnings W-codes)."""

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class PolicyIssue:
    code: str
    line: int
    message: str
    file: str

    def render(self) -> str:
        """``<file>:<line>: <code> <message>`` as printed by ``msentinel policy check``."""
        return f"{self.file}:{self.line}: {self.code} {self.message}"
