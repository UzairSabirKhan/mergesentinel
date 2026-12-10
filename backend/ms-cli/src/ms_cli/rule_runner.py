"""LocalRuleRunner: the CLI's CustomRulePort (FR12.11; D-124, D-216, D-223; spec §6.5).

Runs ``sys.executable -I -S _rule_main.py <input_dir>`` with an empty environment (plus
``SYSTEMROOT`` on Windows, which Python needs to start), cwd = the input folder, and kills it
when the time limit expires. Isolation here is best effort, not a sandbox (SDD AD-2).
"""

import os
import subprocess
import sys
from pathlib import Path

from ms_core.domain.policy.custom import CustomRule, RuleResult, parse_output

RUNNER = Path(__file__).with_name("_rule_main.py")


def _env() -> dict[str, str]:
    if os.name == "nt" and "SYSTEMROOT" in os.environ:
        return {"SYSTEMROOT": os.environ["SYSTEMROOT"]}
    return {}


class LocalRuleRunner:
    def run(self, rule: CustomRule, input_dir: Path, timeout_s: int) -> RuleResult:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", str(RUNNER), str(input_dir)],
                cwd=input_dir, env=_env(), capture_output=True, timeout=timeout_s, check=False,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return RuleResult("timed_out", (), (), f"no result within {timeout_s} s")
        except OSError as exc:
            return RuleResult.failed(f"could not start Python: {exc}")
        if proc.returncode != 0:
            lines = proc.stderr.decode("utf-8", "replace").strip().splitlines()
            return RuleResult.failed(lines[-1] if lines else f"exit code {proc.returncode}")
        return parse_output(proc.stdout)
