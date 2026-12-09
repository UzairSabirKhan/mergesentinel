"""Bug-fix detection from one message line (D-043, D-101)."""

import pytest

from ms_core.domain.risk.labelling import is_bug_fix


@pytest.mark.parametrize(
    ("line", "fix"),
    [
        ("Fix crash on empty body", True),
        ("fixes #42", True),
        ("Add test fixture", False),
        ("docs: fix typo", False),
        ("Refactor error handling", False),
        ('Revert "Fix parser"', False),
        ("Prefix handling", False),
        ("Hotfix: timeouts", True),
        ("Handle Errors in client", True),
        ("Bugfix for redirects (#81)", True),
        ("Patched SSL context", True),
        ("Closes #7", False),
        ("chore(deps): bump urllib3 to fix CVE", False),
        ("Update README", False),
        ("", False),
    ],
)
def test_is_bug_fix(line: str, fix: bool) -> None:
    assert is_bug_fix(line) is fix
