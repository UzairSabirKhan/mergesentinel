"""The public custom-rule API, ms_core.rules (CON-18, FE-8; D-236 subject kinds)."""

import pytest

from ms_core.rules import RuleBase, finding


def test_finding_shape() -> None:
    assert finding("edge", ("a.py", "b.py"), "bad", file="a.py", line=3) == {
        "subject": {"kind": "edge", "value": ["a.py", "b.py"]},
        "message": "bad", "file": "a.py", "line": 3,
    }  # fmt: skip
    assert finding("key", "k", "m") == {
        "subject": {"kind": "key", "value": "k"},
        "message": "m",
        "file": None,
        "line": None,
    }


def test_rulebase_check_must_be_overridden() -> None:
    class Empty(RuleBase):
        rule_id = "E"

    with pytest.raises(NotImplementedError):
        Empty().check({"files": [], "edges": [], "layers": {}})
