"""Import extraction with Tree-sitter (Spec 01 §6; D-060, D-165).

Tree-sitter is the parser only; everything built on the imports is MergeSentinel's own code.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import PurePosixPath

import tree_sitter
import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript

_EXTENSIONS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
}
_LANGUAGES = {
    "python": tree_sitter_python.language,
    "javascript": tree_sitter_javascript.language,
    "typescript": tree_sitter_typescript.language_typescript,
    "tsx": tree_sitter_typescript.language_tsx,
}


@dataclass(frozen=True)
class ImportRef:
    spec: str
    line: int
    kind: str  # "py_abs", "py_rel" or "js"
    names: tuple[str, ...] = ()


def language_for(path: str) -> str | None:
    """Grammar for a supported file (``.py .js .jsx .ts .tsx`` only, D-165), else ``None``."""
    return _EXTENSIONS.get(PurePosixPath(path).suffix)


@cache
def _parser(language: str) -> tree_sitter.Parser:
    return tree_sitter.Parser(tree_sitter.Language(_LANGUAGES[language]()))


def extract_imports(path: str, source: bytes) -> list[ImportRef]:
    """Imports of one file, in source order. Undecodable or unsupported files give ``[]``."""
    language = language_for(path)
    if language is None:
        return []
    try:
        source.decode("utf-8")
    except UnicodeDecodeError:
        return []
    root = _parser(language).parse(source).root_node
    if language == "python":
        return list(_python_imports(root))
    return list(_js_imports(root))


def _walk(node: tree_sitter.Node) -> Iterator[tree_sitter.Node]:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def _text(node: tree_sitter.Node) -> str:
    return (node.text or b"").decode("utf-8")


def _python_imports(root: tree_sitter.Node) -> Iterator[ImportRef]:
    for node in _walk(root):
        line = node.start_point.row + 1
        if node.type == "import_statement":
            for name in node.children_by_field_name("name"):
                dotted = name.child_by_field_name("name") if name.type == "aliased_import" else name
                if dotted is not None:
                    yield ImportRef(_text(dotted), line, "py_abs")
        elif node.type == "import_from_statement":
            module = node.child_by_field_name("module_name")
            if module is None:
                continue
            names = []
            for name in node.children_by_field_name("name"):
                if name.type == "aliased_import":
                    name = name.child_by_field_name("name") or name
                names.append(_text(name))
            spec = _text(module)
            kind = "py_rel" if module.type == "relative_import" else "py_abs"
            yield ImportRef(spec, line, kind, tuple(names))


def _string_value(node: tree_sitter.Node | None) -> str | None:
    """Content of a plain string literal; ``None`` for templates or non-strings."""
    if node is None or node.type != "string":
        return None
    return "".join(_text(c) for c in node.children if c.type == "string_fragment")


def _js_imports(root: tree_sitter.Node) -> Iterator[ImportRef]:
    for node in _walk(root):
        line = node.start_point.row + 1
        if node.type in ("import_statement", "export_statement"):
            source = node.child_by_field_name("source")
            if source is None:  # TypeScript: import d = require("./d")
                clause = next((c for c in node.children if c.type == "import_require_clause"), None)
                source = clause.child_by_field_name("source") if clause is not None else None
            spec = _string_value(source)
            if spec:
                yield ImportRef(spec, line, "js")
        elif node.type == "call_expression":
            function = node.child_by_field_name("function")
            arguments = node.child_by_field_name("arguments")
            if function is None or arguments is None:
                continue
            is_require = function.type == "identifier" and _text(function) == "require"
            if not (is_require or function.type == "import"):
                continue
            args = [c for c in arguments.named_children if c.type != "comment"]
            if len(args) == 1:
                spec = _string_value(args[0])
                if spec:
                    yield ImportRef(spec, line, "js")
