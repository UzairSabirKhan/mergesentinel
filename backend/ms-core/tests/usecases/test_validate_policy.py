"""ValidatePolicy (CD-4b; D-125, D-246, FR8.2, FR16.6)."""

from ms_core.domain.config import Config
from ms_core.usecases.validate_policy import ValidatePolicy
from tests.domain.policy.test_parser import MOCKUP_M8

P = "policies/architecture.apl"


def test_mockup_m8_gives_three_issues() -> None:
    issues = ValidatePolicy().execute(MOCKUP_M8, P, {}, Config())
    assert [(i.code, i.line) for i in issues] == [("E002", 12), ("E003", 13), ("E001", 14)]


def test_draft_replaces_listed_file_of_same_path() -> None:
    config = Config(policies=(P, "policies/extra.apl"))
    others = {P: 'layer old = "x/**"\n', "policies/extra.apl": "allow new -> other\n"}
    draft = 'layer new = "n/**"\nlayer other = "o/**"\n'
    assert ValidatePolicy().execute(draft, P, others, config) == []


def test_other_files_join_the_namespace() -> None:
    config = Config(policies=("policies/base.apl", P))
    others = {"policies/base.apl": 'layer api = "src/api/**"\n'}
    issues = ValidatePolicy().execute('layer api = "lib/**"\n', P, others, config)
    assert [(i.code, i.file) for i in issues] == [("E004", P)]


def test_draft_not_listed_is_checked_after_listed_files() -> None:
    config = Config(policies=("policies/base.apl",))
    others = {"policies/base.apl": 'layer a = "a/**"\n'}
    assert ValidatePolicy().execute("allow a -> a\n", "draft.apl", others, config) == []


def test_missing_listed_file_is_C003() -> None:
    config = Config(policies=("policies/gone.apl", P))
    issues = ValidatePolicy().execute('layer a = "a/**"\n', P, {}, config)
    assert [(i.code, i.file, i.message) for i in issues] == [
        ("C003", "ms-config.yaml", "policy file not found: policies/gone.apl")
    ]
