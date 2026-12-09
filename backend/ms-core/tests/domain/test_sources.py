"""Which files the risk and debt analyses read: supported, and not generated bundles."""

import pytest

from ms_core.domain.sources import is_analysed, is_generated


@pytest.mark.parametrize(
    ("path", "generated"),
    [
        ("dist/axios.js", True),
        ("lib/dist/x.ts", True),
        ("dist/esm/axios.min.js", True),
        ("src/vendor.min.js", True),
        ("distance.py", False),
        ("lib/distutils/x.py", False),
        ("src/a.js", False),
        ("minify.js", False),
    ],
)
def test_is_generated(path: str, generated: bool) -> None:
    assert is_generated(path) is generated


def test_is_analysed() -> None:
    assert is_analysed("lib/core.js") is True
    assert is_analysed("dist/axios.js") is False
    assert is_analysed("README.md") is False
