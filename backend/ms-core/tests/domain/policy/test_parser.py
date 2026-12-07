"""APL tokenizer and recursive-descent parser (Spec 01 §5.1, §5.3; D-093, D-182)."""

import pytest

from ms_core.domain.policy.ast import AllowRule, DenyRule, LayerDecl
from ms_core.domain.policy.parser import parse_apl

P = "policies/architecture.apl"

# Mockup M8 (Chapter 2, Figure 2.5.13), ASCII arrows.
MOCKUP_M8 = """\
# policies/architecture.apl

layer api     = "src/api/**"
layer service = "src/services/**"
layer data    = "src/data/**"
layer edge    = "src/edge/**"

allow api -> service
allow service -> data

deny edge -> data severity critical
allow edge -> data
deny cache -> data
deny edge -> package "pg" severity urgent
"""


def e001(text: str) -> list[tuple[int, str]]:
    return [(i.line, i.message) for i in parse_apl(text, P).issues if i.code == "E001"]


def test_parses_mockup_m8_valid_lines() -> None:
    valid = "\n".join(MOCKUP_M8.splitlines()[:11]) + "\n"
    parsed = parse_apl(valid, P)
    assert parsed.issues == ()
    assert parsed.path == P
    assert parsed.statements == (
        LayerDecl("api", ("src/api/**",), 3, P),
        LayerDecl("service", ("src/services/**",), 4, P),
        LayerDecl("data", ("src/data/**",), 5, P),
        LayerDecl("edge", ("src/edge/**",), 6, P),
        AllowRule("api", "service", 8, P),
        AllowRule("service", "data", 9, P),
        DenyRule("edge", "data", False, False, "critical", 11, P),
    )


def test_mockup_m8_only_line_14_is_a_syntax_error() -> None:
    parsed = parse_apl(MOCKUP_M8, P)
    assert [(i.code, i.line) for i in parsed.issues] == [("E001", 14)]
    assert len(parsed.statements) == 9


def test_invalid_severity_is_E001() -> None:
    assert e001('deny edge -> package "pg" severity urgent') == [
        (1, "invalid severity 'urgent' — expected low, medium, high or critical")
    ]


def test_package_deny_and_transitive_deny() -> None:
    parsed = parse_apl('deny edge -> package "@s/p" severity low\ndeny a ->> b\n', P)
    assert parsed.statements == (
        DenyRule("edge", "@s/p", True, False, "low", 1, P),
        DenyRule("a", "b", False, True, None, 2, P),
    )


def test_transitive_allow_is_E001() -> None:
    assert e001("allow api ->> data") == [(1, "'->>' is only valid in deny rules")]


def test_transitive_package_deny_is_E001() -> None:
    assert [line for line, _ in e001('deny a ->> package "p"')] == [1]


def test_multi_pattern_layer() -> None:
    parsed = parse_apl('layer core = "a/**", "b/**"', P)
    assert parsed.statements == (LayerDecl("core", ("a/**", "b/**"), 1, P),)


def test_comments_blank_lines_crlf_and_no_final_newline() -> None:
    lf = '# head\n\nlayer a = "x/**"  # trailing comment\nallow a -> b'
    crlf = lf.replace("\n", "\r\n")
    assert parse_apl(lf, P) == parse_apl(crlf, P)
    assert parse_apl(lf, P).statements == (
        LayerDecl("a", ("x/**",), 3, P),
        AllowRule("a", "b", 4, P),
    )


def test_hash_inside_string_is_not_a_comment() -> None:
    assert parse_apl('layer a = "x/#y/**"', P).statements == (LayerDecl("a", ("x/#y/**",), 1, P),)


def test_unterminated_string_E001() -> None:
    assert e001('layer a = "src/**') == [(1, "unterminated string")]


def test_names_with_dash_and_underscore_without_spaces() -> None:
    parsed = parse_apl("allow web-ui->core_lib", P)
    assert parsed.statements == (AllowRule("web-ui", "core_lib", 1, P),)


@pytest.mark.parametrize(
    "line",
    [
        'layer = "x"',
        'layer a "x"',
        "layer a =",
        'layer a = "x",',
        "allow a b",
        "allow a ->",
        "deny a -> b severity",
        "deny a -> b extra",
        "permit a -> b",
        'layer a = ""',
        "allow package -> b",
        "deny a -> b ; drop",
    ],
)
def test_malformed_lines_are_one_E001_each(line: str) -> None:
    parsed = parse_apl(f"{line}\nallow ok -> fine\n", P)
    assert [(i.code, i.line) for i in parsed.issues] == [("E001", 1)]
    assert parsed.statements == (AllowRule("ok", "fine", 2, P),)


def test_byte_order_mark_ignored() -> None:
    assert parse_apl('﻿layer a = "x"', P).issues == ()
