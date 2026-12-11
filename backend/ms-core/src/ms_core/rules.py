"""Public API for custom rules (CON-18, FE-8; D-122, D-236; Spec 01 §7).

A rule file defines exactly one subclass of ``RuleBase``::

    from ms_core.rules import RuleBase, finding

    class NoUtilsInApi(RuleBase):
        rule_id = "NO_UTILS_IN_API"
        severity = "medium"            # optional; default: rules.default_deny_severity

        def check(self, graph):
            return [finding("edge", (src, dst), "api must not import utils", file=src)
                    for src, dst in graph["edges"]
                    if src.startswith("src/api/") and dst.startswith("src/utils/")]

``graph`` has ``files`` (sorted paths), ``edges`` (sorted ``[source, target]`` pairs) and
``layers`` (path → layer). ``check`` runs once for the base and once for the head revision; a head
finding whose (rule_id, subject) is not at the base becomes a violation (D-236). Rule files may
import only ``ms_core.rules``, ``re``, ``fnmatch``, ``collections``, ``itertools`` and ``math``,
and are checked with ``ast`` before they run. That check is hygiene, not a sandbox (CON-18).
"""

SUBJECT_KINDS = ("file", "edge", "layer", "modules", "key")


class RuleBase:
    """Base class of every custom rule."""

    rule_id: str = ""
    severity: str | None = None

    def check(self, graph: dict) -> list[dict]:
        raise NotImplementedError("a custom rule must implement check(self, graph)")


def finding(
    kind: str, value: str | tuple[str, ...] | list[str], message: str,
    file: str | None = None, line: int | None = None,
) -> dict:  # fmt: skip
    """One finding. ``kind`` is one of SUBJECT_KINDS; an ``edge`` value is (source, target), a
    ``modules`` value a list of paths, any other value a string."""
    plain = list(value) if isinstance(value, (tuple, list)) else value
    return {"subject": {"kind": kind, "value": plain}, "message": message, "file": file,
            "line": line}  # fmt: skip
