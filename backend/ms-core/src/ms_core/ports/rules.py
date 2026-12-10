"""CustomRulePort (SDD CD-5): runs one custom rule against prepared input, with a time limit.

``input_dir`` holds ``rule.py``, ``base.json`` and ``head.json``. The CLI adapter is
LocalRuleRunner (a child Python process); the hosted adapter comes in Plan 04.
"""

from pathlib import Path
from typing import Protocol, runtime_checkable

from ms_core.domain.policy.custom import CustomRule, RuleResult


@runtime_checkable
class CustomRulePort(Protocol):
    def run(self, rule: CustomRule, input_dir: Path, timeout_s: int) -> RuleResult: ...
