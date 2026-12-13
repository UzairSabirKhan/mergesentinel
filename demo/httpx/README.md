# Demo kit: encode/httpx (D-185, D-198)

The demo repository is encode/httpx (D-185). These files stage it so one small change shows all three
engines and three rule types, offline.

| File | Goes to |
|---|---|
| `ms-config.yaml` | root of the httpx fork's default branch |
| `policies/architecture.apl` | `policies/` on the default branch |
| `rules/transport_imports.py` | `rules/` on the default branch |
| `demo-change.patch` | the demo branch (one line: a transport imports the client) |
| `expected-*.txt` | the output recorded on 2026-12-13 (offline, local copy) |

The policy and the rule are drafts written by Claude from httpx's package structure. D-098 asks for
policies drafted from documented structure and reviewed, so Momin should review them before they go
on a public fork.

## Steps

```bash
git clone https://github.com/<you>/httpx && cd httpx          # your fork of encode/httpx
cp -r <mergesentinel>/demo/httpx/{ms-config.yaml,policies,rules} .
git add ms-config.yaml policies rules && git commit -m "MergeSentinel configuration" && git push
git fetch origin && git remote set-head origin --auto
git checkout -b demo/transport-shortcut && git am <mergesentinel>/demo/httpx/demo-change.patch

# Disconnect the network here for the Ethernet Test.
msentinel policy check policies/architecture.apl              # valid, exit 0
msentinel retrain                                              # about 1-2 min on httpx
msentinel analyze                                              # rules "not run"
msentinel analyze --run-custom-rules                           # 3 new violations, exit 1
```

## What the demo shows

- **APL deny** (HIGH): `httpx/_transports/default.py` imports the client, denied by
  `deny transports -> client`, with line, explanation and fix.
- **Built-in excessive coupling** (MEDIUM): the file's fan-out goes from 7 to 8, above the demo limit of
  7. The limit is set at the file's current fan-out on purpose; files already above it are not
  reported, because only newly exceeded limits are.
- **Custom rule** (MEDIUM): `TRANSPORT_IMPORT_ALLOWLIST`, a RuleBase rule APL cannot express directly.
- Risk (baseline model: httpx has too few labelled positives for its own model, V-21), Change Impact
  Score, CDI delta (Limited Debt Mode, provisional), PR Quality Category, exit status 1.

## Known limits

- No circular-dependency violation: the cycle rule works on directories, and `httpx` and
  `httpx/_transports` already depend on each other at the base, so no new cycle can appear.
- A one-line change scores very low risk.
