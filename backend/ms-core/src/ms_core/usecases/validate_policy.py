"""ValidatePolicy (CD-4b): check one policy file as part of its policy set (D-125, D-246).

Shared by screen M8 (the validator) and ``msentinel policy check`` (FR8.2, FR16.6).
"""

from ms_core.domain.config import Config
from ms_core.domain.policy.errors import PolicyIssue
from ms_core.domain.policy.parser import parse_apl
from ms_core.domain.policy.policy_set import build_policy_set

CONFIG_FILE = "ms-config.yaml"


class ValidatePolicy:
    def execute(
        self,
        draft_text: str,
        draft_path: str,
        other_files: dict[str, str],
        config: Config,
    ) -> list[PolicyIssue]:
        """Issues of the policy set in which the draft replaces the file of the same path.

        A draft that is not listed in ``policies`` is checked after the listed files. A listed
        file that is not in ``other_files`` is reported as C003 and left out.
        """
        issues: list[PolicyIssue] = []
        order = list(config.policies)
        if draft_path not in order:
            order.append(draft_path)
        parsed = []
        for path in order:
            if path == draft_path:
                parsed.append(parse_apl(draft_text, path))
            elif path in other_files:
                parsed.append(parse_apl(other_files[path], path))
            else:
                issues.append(PolicyIssue("C003", 1, f"policy file not found: {path}", CONFIG_FILE))
        policy_set = build_policy_set(parsed, config.default_deny_severity)
        return issues + list(policy_set.issues)
