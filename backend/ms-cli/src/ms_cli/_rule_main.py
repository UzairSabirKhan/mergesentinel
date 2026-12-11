"""Child process for one custom rule (CON-18, FE-8; D-236; pre-demo design §2).

Run as ``python -I _rule_main.py <input_dir>`` with an empty environment. Loads ``rule.py`` from the
input folder, instantiates its one ``RuleBase`` subclass, calls ``check`` on ``base.json`` then
``head.json``, and writes ``{"base": [...], "head": [...]}`` to stdout. Anything the rule prints
goes to stderr so debugging output cannot corrupt the result.
"""

import importlib.util
import json
import sys
from pathlib import Path

from ms_core.rules import RuleBase


def main() -> int:
    folder = Path(sys.argv[1])
    result = sys.stdout
    sys.stdout = sys.stderr
    spec = importlib.util.spec_from_file_location("ms_custom_rule", folder / "rule.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    classes = [
        c for c in vars(module).values()
        if isinstance(c, type) and issubclass(c, RuleBase) and c is not RuleBase
        and c.__module__ == module.__name__
    ]  # fmt: skip
    if len(classes) != 1:
        raise SystemExit("the rule file must define exactly one RuleBase subclass")
    rule = classes[0]()
    out = {}
    for side in ("base", "head"):
        graph = json.loads((folder / f"{side}.json").read_text(encoding="utf-8"))
        out[side] = rule.check(graph)
    json.dump(out, result)
    result.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
