"""Import resolution (Spec 01 §6; D-097: relative and package imports only, no tsconfig aliases).

Python: absolute modules from the repository root, then ``src/``; ``x.py`` before
``x/__init__.py``; ``from m import n`` tries the submodule ``m/n`` before ``m``. JS/TS: the
path, then ``.ts .tsx .js .jsx``, then ``/index`` with those extensions. An unresolved absolute
import becomes a ``package:`` node; an unresolved relative import gives no edge.
"""

import posixpath

from ms_core.domain.architecture.graph import PACKAGE_PREFIX
from ms_core.domain.architecture.imports import ImportRef

PYTHON_ROOTS = ("", "src")
JS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx")
# A TypeScript ESM/NodeNext import names the emitted file; its source is .ts or .tsx (Uzair,
# 2026-12-11). Tried only after the exact path, so a committed .js file still wins.
_TS_SOURCES = {".js": (".ts", ".tsx"), ".jsx": (".tsx",)}


def resolve_import(importer: str, ref: ImportRef, files: frozenset[str]) -> tuple[str, ...]:
    """Targets of one import, in a stable order and without duplicates."""
    if ref.kind == "js":
        targets = _resolve_js(importer, ref.spec, files)
    elif ref.kind == "py_rel":
        targets = _resolve_python_relative(importer, ref, files)
    else:
        targets = _resolve_python_absolute(ref, files)
    return tuple(dict.fromkeys(targets))


def _python_module(base: str, dotted: str, files: frozenset[str]) -> str | None:
    stem = posixpath.join(base, *dotted.split(".")) if dotted else base
    for candidate in (f"{stem}.py", posixpath.join(stem, "__init__.py")):
        candidate = candidate.lstrip("/")
        if candidate in files:
            return candidate
    return None


def _from_targets(
    base: str, module: str, names: tuple[str, ...], files: frozenset[str]
) -> list[str]:
    """``from module import names``: each name as a submodule, else the module itself."""
    found: list[str] = []
    needs_module = not names
    for name in names:
        sub = _python_module(base, f"{module}.{name}" if module else name, files)
        if sub is not None:
            found.append(sub)
        else:
            needs_module = True
    if needs_module and (module or base):
        target = _python_module(base, module, files)
        if target is not None:
            found.append(target)
    return found


def _resolve_python_absolute(ref: ImportRef, files: frozenset[str]) -> list[str]:
    for root in PYTHON_ROOTS:
        found = _from_targets(root, ref.spec, ref.names, files)
        if found:
            return found
    return [PACKAGE_PREFIX + ref.spec.split(".")[0]]


def _resolve_python_relative(importer: str, ref: ImportRef, files: frozenset[str]) -> list[str]:
    level = len(ref.spec) - len(ref.spec.lstrip("."))
    module = ref.spec[level:]
    base = posixpath.dirname(importer)
    for _ in range(level - 1):
        if not base:
            return []
        base = posixpath.dirname(base)
    return _from_targets(base, module, ref.names, files)


def _resolve_js(importer: str, spec: str, files: frozenset[str]) -> list[str]:
    if spec.startswith(("./", "../")) or spec in (".", ".."):
        path = posixpath.normpath(posixpath.join(posixpath.dirname(importer), spec))
        if path.startswith(".."):
            return []
        candidates = [path]
        stem, ext = posixpath.splitext(path)
        candidates += [stem + ts for ts in _TS_SOURCES.get(ext, ())]  # NodeNext: ./b.js -> b.ts
        candidates += [path + ext for ext in JS_EXTENSIONS]
        candidates += [posixpath.join(path, "index" + ext) for ext in JS_EXTENSIONS]
        for candidate in candidates:
            if candidate in files:
                return [candidate]
        return []
    if spec.startswith("/"):
        return []
    parts = spec.split("/")
    name = "/".join(parts[:2]) if spec.startswith("@") and len(parts) > 1 else parts[0]
    return [PACKAGE_PREFIX + name]
