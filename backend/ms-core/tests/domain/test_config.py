"""ms-config.yaml loader (Spec 01 §4; FR12.12, FR12.13; D-168, D-170, D-189, D-255)."""

from ms_core.domain.config import Config, load_config

# Mockup M3 (Chapter 2, Figure 2.5.6), verbatim; line 12 is cut off in the figure and is
# completed with the obvious closing email.
MOCKUP_M3 = """\
policies:
  - policies/architecture.apl
rules:
  default_deny_severity: high
  closed_layer_severity: high
  excessive_coupling: { max_fan_in: 20, max_fan_out: 15 }
  custom_rule_timeout_seconds: 10
risk_bands: { medium: 0.30, high: 0.60, critical: 0.80 }
summaries:
  enabled: true
teams:
  platform: { members: ["@priya-sharma", "priya@acme.com", "@alex-chen", "alex@acme.com"] }
  data: { members: ["@david-k", "david@acme.com"] }
"""


def codes(issues: list) -> list[tuple[str, int]]:
    return [(i.code, i.line) for i in issues]


def test_missing_file_gives_defaults() -> None:
    config, issues = load_config(None)
    assert issues == []
    assert config == Config()
    assert config.policies == ()
    assert config.default_deny_severity == "high"
    assert config.closed_layer_severity == "high"
    assert (config.max_fan_in, config.max_fan_out) == (20, 15)
    assert config.custom_rule_timeout_seconds == 10
    assert config.custom_rules == ()
    assert config.risk_bands == (0.30, 0.60, 0.85)
    assert config.summaries_enabled is False
    assert config.teams == {}


def test_empty_file_gives_defaults() -> None:
    assert load_config("") == (Config(), [])
    assert load_config("# only a comment\n") == (Config(), [])


def test_mockup_m3_config_parses() -> None:
    config, issues = load_config(MOCKUP_M3)
    assert issues == []
    assert config.policies == ("policies/architecture.apl",)
    assert config.risk_bands == (0.30, 0.60, 0.80)
    assert config.summaries_enabled is True
    assert config.teams == {
        "platform": ("@priya-sharma", "priya@acme.com", "@alex-chen", "alex@acme.com"),
        "data": ("@david-k", "david@acme.com"),
    }


def test_yaml_syntax_error_C001_has_line() -> None:
    config, issues = load_config("policies:\n  - a.apl\nrules: [unclosed\n")
    assert [i.code for i in issues] == ["C001"]
    assert issues[0].line == 3
    assert issues[0].file == "ms-config.yaml"
    assert config == Config()


def test_unknown_key_C002_ignored() -> None:
    config, issues = load_config("policies: [a.apl]\nrulez:\n  x: 1\nrules:\n  colour: red\n")
    assert codes(issues) == [("C002", 2), ("C002", 5)]
    assert "rulez" in issues[0].message
    assert config.policies == ("a.apl",)


def test_invalid_severity_value_C002() -> None:
    config, issues = load_config("rules:\n  default_deny_severity: urgent\n")
    assert codes(issues) == [("C002", 2)]
    assert "urgent" in issues[0].message
    assert config.default_deny_severity == "high"


def test_wrong_type_C002_keeps_default_and_rest_applies() -> None:
    text = "rules:\n  custom_rule_timeout_seconds: soon\n  closed_layer_severity: low\n"
    config, issues = load_config(text)
    assert codes(issues) == [("C002", 2)]
    assert config.custom_rule_timeout_seconds == 10
    assert config.closed_layer_severity == "low"


def test_risk_bands_out_of_order_C002_keeps_defaults() -> None:
    config, issues = load_config("risk_bands: { medium: 0.7, high: 0.6, critical: 0.9 }\n")
    assert codes(issues) == [("C002", 1)]
    assert config.risk_bands == (0.30, 0.60, 0.85)


def test_top_level_not_a_mapping_C002() -> None:
    config, issues = load_config("- just\n- a list\n")
    assert codes(issues) == [("C002", 1)]
    assert config == Config()


def test_yaml_tag_is_C001_not_a_crash() -> None:
    config, issues = load_config("policies: !include x.apl\n")
    assert [(i.code, i.line) for i in issues] == [("C001", 1)]
    assert config == Config()


def test_policy_paths_are_normalised() -> None:
    text = "policies: [./policies/a.apl, 'policies\\\\b.apl', policies//c.apl]\n"
    config, issues = load_config(text)
    assert issues == []
    assert config.policies == ("policies/a.apl", "policies/b.apl", "policies/c.apl")


def test_policy_path_outside_repository_C002() -> None:
    config, issues = load_config("policies: [../x.apl, /etc/y.apl, ok.apl]\n")
    assert [i.code for i in issues] == ["C002", "C002"]
    assert config.policies == ("ok.apl",)


def test_erosion_thresholds() -> None:
    text = "erosion:\n  eroding_above: 2\n  recovering_below: -1\n  bogus: 1\n"
    config, issues = load_config(text, "ms-config.yaml")
    assert (config.erosion_eroding_above, config.erosion_recovering_below) == (2, -1)
    assert [(i.code, i.line, i.message) for i in issues] == [
        ("C002", 4, "unknown key 'erosion.bogus' (ignored)")
    ]
    assert (Config().erosion_eroding_above, Config().erosion_recovering_below) == (0, 0)
    bad, issues = load_config("erosion:\n  eroding_above: lots\n", "ms-config.yaml")
    assert bad.erosion_eroding_above == 0
    assert issues[0].message == "'erosion.eroding_above' must be an integer, got 'lots'"
