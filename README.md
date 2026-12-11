# MergeSentinel

Repository-Specific Risk Intelligence and Architectural Policy Enforcement for Pull Request Governance.

Final Year Project (BS Software Engineering), Uzair Sabir Khan and Momin Ahmad Rao; supervisor Dr. Najmun Nisa.

MergeSentinel reports findings only. It does not block or approve merges.

## What is here

| Path | Contents |
|---|---|
| `backend/ms-core` | The analysis core (hexagonal): architecture graph and APL policies, risk model, CDI, history |
| `backend/ms-cli` | `msentinel`, the offline command-line interface |
| `evaluation/`, `scripts/` | Offline evaluation, baseline build, wheelhouse build, offline rehearsal |
| `docs/specs/`, `docs/superpowers/specs/` | Specifications |
| `docs/superpowers/plans/`, `docs/superpowers/ledgers/` | Implementation plans and execution records |

The hosted platform (GitHub integration and dashboard) is not in this repository yet.

## Install (development)

Requires Python 3.14, git and [uv](https://docs.astral.sh/uv/).

```bash
make venv     # .venv with ms-core, ms-cli, test and evaluation dependencies
make test     # ms-core, ms-cli and evaluation tests
make lint     # ruff check and format check
```

## Install offline (Ethernet Test)

With network, build a wheelhouse for the target machine:

```bash
scripts/build_wheelhouse.sh wheelhouse linux      # or: windows (rehearse on Windows itself)
```

Then, with the network disconnected:

```bash
python3.14 -m venv ms && ms/bin/pip install --no-index --find-links wheelhouse msentinel
scripts/ethernet_test.sh wheelhouse <repository> [policy-file]   # full logged rehearsal
```

## Use

Run inside a full (non-shallow) clone whose `origin/HEAD` names the default branch.

```bash
msentinel retrain                        # replay history, record merges, train or keep the baseline
msentinel analyze                        # report the current branch against its merge base
msentinel analyze --run-custom-rules     # also run the Python custom rules in ms-config.yaml
msentinel policy check policies/architecture.apl
```

- `analyze` exits 0 when there are no new violations, 1 when there are, and 2 on error.
- `--base <branch>` picks another base branch.
- `--model-dir <path>` keeps results and models somewhere other than `.git/mergesentinel/`.
- Policies and configuration are always read from the default branch at the merge base, so a branch cannot weaken the policies it is checked against.

## Configure

`ms-config.yaml` at the repository root:

```yaml
policies:
  - policies/architecture.apl
custom_rules:
  - rules/no_utils_in_api.py
rules:
  default_deny_severity: high
  custom_rule_timeout_seconds: 10
risk_bands: { medium: 0.30, high: 0.60, critical: 0.80 }
erosion: { eroding_above: 0, recovering_below: 0 }
```

`policies/architecture.apl`, in the Architecture Policy Language:

```
layer api      = "src/api/**"
layer services = "src/services/**"
layer data     = "src/data/**"
allow api -> services
deny  api ->> data severity critical
```

A custom rule subclasses `RuleBase` and may import only `ms_core.rules`, `re`, `fnmatch`,
`collections`, `itertools` and `math`:

```python
from ms_core.rules import RuleBase, finding

class NoUtilsInApi(RuleBase):
    rule_id = "NO_UTILS_IN_API"
    severity = "medium"

    def check(self, graph):
        return [finding("edge", (src, dst), "api must not import utils", file=src)
                for src, dst in graph["edges"]
                if src.startswith("src/api/") and dst.startswith("src/utils/")]
```

Custom rules are your repository's own code. They are checked with Python's `ast` module and run
in a separate process with a time limit, but they are not sandboxed, which is why the CLI runs
them only with `--run-custom-rules`.

## Development method

Spec- and test-driven: specifications live in `docs/specs/` and `docs/superpowers/specs/`, plans in
`docs/superpowers/plans/`, and every production change starts from a failing test.
