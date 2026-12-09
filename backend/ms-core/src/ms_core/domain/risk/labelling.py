"""Change labelling (D-043, D-099–D-101): bug-fix detection, SZZ-inspired and revert-based."""

import re

_FIX_WORDS = (
    "fix|fixes|fixed|fixing|bug|bugs|bugfix|bugfixes|patch|patches|patched|hotfix|hotfixes|"
    "defect|defects|error|errors|crash|crashes|crashed"
)
_FIX = re.compile(rf"\b(?:{_FIX_WORDS})\b|\bfixes\s+#\d+", re.IGNORECASE)
# Exclusions match the word and its inflections ("formatting", "renamed", "docs:").
_EXCLUDE = re.compile(r"\b(?:refactor|style|format|lint|cleanup|rename|docs|chore)\w*", re.I)


def is_bug_fix(message_line: str) -> bool:
    """D-043 keywords or ``fixes #N``, minus exclusions, never a ``Revert`` (D-101)."""
    line = message_line.strip()
    if not line or line.startswith("Revert"):
        return False
    return _FIX.search(line) is not None and _EXCLUDE.search(line) is None
