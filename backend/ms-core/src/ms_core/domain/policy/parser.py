"""APL tokenizer and hand-written recursive-descent parser (Spec 01 §5.1; D-093, D-182).

One statement per line. A bad line yields exactly one E001 and parsing continues with the
next line, so the validator (screen M8) and ``msentinel policy check`` list every error.
"""

import re
from dataclasses import dataclass

from ms_core.domain.config import SEVERITIES
from ms_core.domain.policy.ast import AllowRule, DenyRule, LayerDecl, PolicyFile, Statement
from ms_core.domain.policy.errors import PolicyIssue

KEYWORDS = frozenset({"layer", "allow", "deny", "package", "severity"})
_NAME = re.compile(r"[A-Za-z](?:[A-Za-z0-9_]|-(?!>))*")
_SPACE = re.compile(r"[ \t]+")


@dataclass(frozen=True)
class Token:
    kind: str  # NAME, STRING, ARROW, TARROW, EQUALS, COMMA, END
    value: str


class AplSyntaxError(Exception):
    """One E001 for the current line."""


def tokenize(line: str) -> list[Token]:
    """Tokens of one line; a ``#`` outside a string starts a comment."""
    tokens: list[Token] = []
    i = 0
    while i < len(line):
        char = line[i]
        if space := _SPACE.match(line, i):
            i = space.end()
        elif char == "#":
            break
        elif line.startswith("->>", i):
            tokens.append(Token("TARROW", "->>"))
            i += 3
        elif line.startswith("->", i):
            tokens.append(Token("ARROW", "->"))
            i += 2
        elif char == "=":
            tokens.append(Token("EQUALS", "="))
            i += 1
        elif char == ",":
            tokens.append(Token("COMMA", ","))
            i += 1
        elif char == '"':
            end = line.find('"', i + 1)
            if end == -1:
                raise AplSyntaxError("unterminated string")
            tokens.append(Token("STRING", line[i + 1 : end]))
            i = end + 1
        elif name := _NAME.match(line, i):
            tokens.append(Token("NAME", name.group()))
            i = name.end()
        else:
            raise AplSyntaxError(f"unexpected character '{char}'")
    tokens.append(Token("END", ""))
    return tokens


class _LineParser:
    def __init__(self, tokens: list[Token], line: int, path: str) -> None:
        self.tokens = tokens
        self.pos = 0
        self.line = line
        self.path = path

    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def take(self, kind: str, expected: str) -> Token:
        token = self.current
        if token.kind != kind:
            found = token.value or "end of line"
            raise AplSyntaxError(f"expected {expected}, found '{found}'")
        self.pos += 1
        return token

    def keyword(self, word: str) -> bool:
        if self.current.kind == "NAME" and self.current.value == word:
            self.pos += 1
            return True
        return False

    def name(self, what: str) -> str:
        value = self.take("NAME", what).value
        if value in KEYWORDS:
            raise AplSyntaxError(f"'{value}' is a reserved word and cannot be a {what}")
        return value

    def end(self) -> None:
        self.take("END", "end of line")

    def statement(self) -> Statement:
        if self.keyword("layer"):
            return self.layer()
        if self.keyword("allow"):
            return self.allow()
        if self.keyword("deny"):
            return self.deny()
        found = self.current.value or "end of line"
        raise AplSyntaxError(f"expected 'layer', 'allow' or 'deny', found '{found}'")

    def pattern(self) -> str:
        value = self.take("STRING", "a quoted pattern").value
        if not value:
            raise AplSyntaxError("empty pattern")
        return value

    def layer(self) -> LayerDecl:
        name = self.name("layer name")
        self.take("EQUALS", "'='")
        patterns = [self.pattern()]
        while self.current.kind == "COMMA":
            self.pos += 1
            patterns.append(self.pattern())
        self.end()
        return LayerDecl(name, tuple(patterns), self.line, self.path)

    def allow(self) -> AllowRule:
        source = self.name("layer name")
        if self.current.kind == "TARROW":
            raise AplSyntaxError("'->>' is only valid in deny rules")
        self.take("ARROW", "'->'")
        target = self.name("layer name")
        self.end()
        return AllowRule(source, target, self.line, self.path)

    def deny(self) -> DenyRule:
        source = self.name("layer name")
        transitive = self.current.kind == "TARROW"
        if transitive:
            self.pos += 1
        else:
            self.take("ARROW", "'->' or '->>'")
        if self.keyword("package"):
            if transitive:
                raise AplSyntaxError("'->>' cannot target a package")
            target = self.take("STRING", "a quoted package name").value
            if not target:
                raise AplSyntaxError("empty package name")
            is_package = True
        else:
            target = self.name("layer name")
            is_package = False
        severity = None
        if self.keyword("severity"):
            token = self.current
            if token.kind != "NAME":
                raise AplSyntaxError("expected a severity after 'severity'")
            if token.value not in SEVERITIES:
                raise AplSyntaxError(
                    f"invalid severity '{token.value}' — expected low, medium, high or critical"
                )
            severity = token.value
            self.pos += 1
        self.end()
        return DenyRule(source, target, is_package, transitive, severity, self.line, self.path)


def parse_apl(text: str, path: str) -> PolicyFile:
    """Parse one ``.apl`` file. Never raises on bad input."""
    text = text.removeprefix("﻿").replace("\r\n", "\n").replace("\r", "\n")
    statements: list[Statement] = []
    issues: list[PolicyIssue] = []
    for number, line in enumerate(text.split("\n"), start=1):
        try:
            tokens = tokenize(line)
            if tokens[0].kind == "END":
                continue
            statements.append(_LineParser(tokens, number, path).statement())
        except AplSyntaxError as exc:
            issues.append(PolicyIssue("E001", number, str(exc), path))
    return PolicyFile(path, tuple(statements), tuple(issues))
