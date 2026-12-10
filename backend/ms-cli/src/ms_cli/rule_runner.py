"""LocalRuleRunner: the CLI's CustomRulePort (FR12.11; D-124, D-216, D-223; spec §6.5).

Runs ``sys.executable -I -S _rule_main.py <input_dir>`` with an empty environment (plus
``SYSTEMROOT`` on Windows, which Python needs to start), cwd = the input folder, and kills it
when the time limit expires or either pipe passes 1 MiB. Isolation here is best effort, not a sandbox (SDD AD-2).
"""

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import IO

from ms_core.domain.policy.custom import MAX_OUTPUT_BYTES, CustomRule, RuleResult, parse_output

RUNNER = Path(__file__).with_name("_rule_main.py")
MAX_STDERR_BYTES = 1024 * 1024  # a rule's prints go to stderr (see _rule_main)


def _env() -> dict[str, str]:
    if os.name == "nt" and "SYSTEMROOT" in os.environ:
        return {"SYSTEMROOT": os.environ["SYSTEMROOT"]}
    return {}


class _CappedReader(threading.Thread):
    """Drains one pipe, keeping at most ``cap`` bytes; past the cap it kills the child, so a
    flooding rule cannot exhaust the parent's memory before the time limit."""

    def __init__(self, pipe: IO[bytes], cap: int, proc: subprocess.Popen[bytes]) -> None:
        super().__init__(daemon=True)
        self._pipe, self._cap, self._proc = pipe, cap, proc
        self.chunks: list[bytes] = []
        self.size = 0
        self.overflow = False

    def run(self) -> None:
        while chunk := self._pipe.read1(65536):
            self.size += len(chunk)
            if self.size > self._cap:
                self.overflow = True
                self._proc.kill()
                break
            self.chunks.append(chunk)
        self._pipe.close()

    @property
    def data(self) -> bytes:
        return b"".join(self.chunks)


class LocalRuleRunner:
    def run(self, rule: CustomRule, input_dir: Path, timeout_s: int) -> RuleResult:
        try:
            proc = subprocess.Popen(
                [sys.executable, "-I", "-S", str(RUNNER), str(input_dir)],
                cwd=input_dir, env=_env(), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )  # fmt: skip
        except OSError as exc:
            return RuleResult.failed(f"could not start Python: {exc}")
        out = _CappedReader(proc.stdout, MAX_OUTPUT_BYTES, proc)  # type: ignore[arg-type]
        err = _CappedReader(proc.stderr, MAX_STDERR_BYTES, proc)  # type: ignore[arg-type]
        out.start()
        err.start()
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            out.join()
            err.join()
            return RuleResult("timed_out", (), (), f"no result within {timeout_s} s")
        out.join()
        err.join()
        if out.overflow:
            return RuleResult.failed("output larger than 1 MiB")
        if err.overflow:
            return RuleResult.failed("diagnostic output larger than 1 MiB")
        if proc.returncode != 0:
            lines = err.data.decode("utf-8", "replace").strip().splitlines()
            return RuleResult.failed(lines[-1] if lines else f"exit code {proc.returncode}")
        return parse_output(out.data)
