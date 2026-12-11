"""Tree-sitter import extraction (Spec 01 §6; D-060, D-097, D-165)."""

import pytest

from ms_core.domain.architecture.imports import ImportRef, extract_imports, language_for


@pytest.mark.parametrize(
    ("path", "language"),
    [
        ("a/b.py", "python"),
        ("a/b.js", "javascript"),
        ("a/b.jsx", "javascript"),
        ("a/b.ts", "typescript"),
        ("a/b.tsx", "tsx"),
        ("a/b.mjs", None),
        ("a/b.d.ts", "typescript"),
        ("README.md", None),
    ],
)
def test_language_for(path: str, language: str | None) -> None:
    assert language_for(path) == language


def test_python_import_dotted() -> None:
    assert extract_imports("m.py", b"import a.b\n") == [ImportRef("a.b", 1, "py_abs")]


def test_python_import_several_and_alias() -> None:
    assert extract_imports("m.py", b"import a.b as c, d\n") == [
        ImportRef("a.b", 1, "py_abs"),
        ImportRef("d", 1, "py_abs"),
    ]


def test_python_from_import() -> None:
    assert extract_imports("m.py", b"from a import b\n") == [ImportRef("a", 1, "py_abs", ("b",))]


def test_python_relative_from_import() -> None:
    assert extract_imports("m.py", b"\n\nfrom ..x import y, z as w\n") == [
        ImportRef("..x", 3, "py_rel", ("y", "z"))
    ]


def test_python_bare_relative_and_star() -> None:
    assert extract_imports("m.py", b"from . import sib\nfrom .pkg import *\n") == [
        ImportRef(".", 1, "py_rel", ("sib",)),
        ImportRef(".pkg", 2, "py_rel", ()),
    ]


def test_python_nested_import_inside_function() -> None:
    src = b"def f():\n    import inner\n"
    assert extract_imports("m.py", src) == [ImportRef("inner", 2, "py_abs")]


def test_python_syntax_error_keeps_valid_imports() -> None:
    src = b"import a\ndef broken(:\n    pass\nimport b\n"
    specs = [r.spec for r in extract_imports("m.py", src)]
    assert "a" in specs
    assert "b" in specs


def test_js_import_export_require_dynamic() -> None:
    src = (
        b"import x from './a';\n"
        b'export * from "../b";\n'
        b"const c = require('c');\n"
        b"const d = import('d');\n"
        b"export { e } from './e';\n"
        b"import './side-effect';\n"
    )
    assert extract_imports("m.js", src) == [
        ImportRef("./a", 1, "js"),
        ImportRef("../b", 2, "js"),
        ImportRef("c", 3, "js"),
        ImportRef("d", 4, "js"),
        ImportRef("./e", 5, "js"),
        ImportRef("./side-effect", 6, "js"),
    ]


def test_ts_import_equals_require() -> None:
    source = b'import d = require("./d");\nimport e = Namespace.E;\n'
    assert extract_imports("x.ts", source) == [ImportRef("./d", 1, "js")]


def test_js_non_literal_require_ignored() -> None:
    assert extract_imports("m.js", b"const m = require(name);\nimport(`./x${y}`);\n") == []


def test_tsx_with_jsx_parses() -> None:
    src = (
        b"import React from 'react';\n"
        b"import type { P } from './props';\n"
        b'export const C = (p: P) => <div className="x">{p.a}</div>;\n'
    )
    assert extract_imports("c.tsx", src) == [
        ImportRef("react", 1, "js"),
        ImportRef("./props", 2, "js"),
    ]


def test_typescript_file() -> None:
    src = b"import { a } from '../lib/a';\nlet v: number = 1;\n"
    assert extract_imports("x.ts", src) == [ImportRef("../lib/a", 1, "js")]


def test_non_utf8_bytes_yield_empty() -> None:
    assert extract_imports("m.py", b"import a\n\xff\xfe\x00bad = '\xe9'\n") == []


def test_unsupported_extension_yields_empty() -> None:
    assert extract_imports("notes.md", b"import a\n") == []
