"""Which files the risk and debt analyses read (D-165; Uzair's decision of 2026-12-09).

Generated bundles are left out of labelling and features: they are written by release builds,
not by developers, so blaming them labels build commits as bug introducers (58% of axios's
blamed lines in the pilot). A file is generated if a path segment is ``dist`` or its name ends
in ``.min.js``. The architecture graph (Module 5) is unchanged by this rule.
"""

from pathlib import PurePosixPath

from ms_core.domain.architecture.imports import language_for


def is_generated(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return "dist" in parts[:-1] or path.endswith(".min.js")


def is_analysed(path: str) -> bool:
    return language_for(path) is not None and not is_generated(path)
