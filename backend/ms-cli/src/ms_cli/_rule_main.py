"""Child process for one custom rule (spec §6.5). Standard library only; run as
``python -I -S _rule_main.py <input_dir>`` with an empty environment.

Loads ``rule.py`` from the input folder, calls ``check`` on ``base.json`` then ``head.json``,
and writes ``{"base": [...], "head": [...]}`` to stdout. Anything the rule prints goes to
stderr so debugging output cannot corrupt the result.
"""

import importlib.util
import json
import sys
from pathlib import Path


def main() -> int:
    folder = Path(sys.argv[1])
    result = sys.stdout
    sys.stdout = sys.stderr
    spec = importlib.util.spec_from_file_location("ms_custom_rule", folder / "rule.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = {}
    for side in ("base", "head"):
        graph = json.loads((folder / f"{side}.json").read_text(encoding="utf-8"))
        out[side] = module.check(graph)
    json.dump(out, result)
    result.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
