import fnmatch

from ms_core.rules import RuleBase, finding

ALLOWED = (
    "httpx/_transports/*", "httpx/_config.py", "httpx/_exceptions.py", "httpx/_models.py",
    "httpx/_types.py", "httpx/_urls.py", "httpx/_utils.py", "httpx/_content.py",
)


class TransportImportAllowList(RuleBase):
    """Transports may depend only on the shared model and config modules."""

    rule_id = "TRANSPORT_IMPORT_ALLOWLIST"
    severity = "medium"

    def check(self, graph):
        return [
            finding("edge", (src, dst), f"transport imports {dst}, which is outside its allow-list",
                    file=src)
            for src, dst in graph["edges"]
            if fnmatch.fnmatch(src, "httpx/_transports/*")
            and dst.startswith("httpx/")
            and not any(fnmatch.fnmatch(dst, pattern) for pattern in ALLOWED)
        ]
