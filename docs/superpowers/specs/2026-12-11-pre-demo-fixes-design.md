# Pre-demo fixes (2026-12-11)

Decided by Uzair on 2026-12-11 after the whole-codebase review and the five-repository degradation
measurements (httpx, flask, requests, express, axios). Branch: `feat/plan-03-analysis-cli`.
Authority order: decision log → Chapter 3 (SDD) → specs → plans.

## 1. Degradation: size-adjusted CDI with a percentile rule (supersedes Plan 03 spec §11.5)

Why: per-merge "median + 2.5 scaled MAD" flagged 9.5–27.8% of measured merges as sudden on the five
histories; the MAD floor changed nothing (MAD was never 0). Measured alternatives: per-line CDI
2.0–10.6% but flags tiny merges (median 5–34 lines); size-adjusted CDI with MAD 4.6–23.4%;
top 2.5% of past CDIs 0.8–4.9%; size-adjusted + top 2.5%: 1.0–4.9%.

- Each recorded merge stores **lines changed** (added + deleted, supported files only, the same
  filter the risk features use).
- **Size adjustment** (D-111's log(lines changed) control): over the reference merges (the oldest
  200 merges with a measured change, or all of them while fewer exist), fit
  `CDI ≈ a + b·log(1 + lines changed)` by least squares; the **adjusted CDI** is the residual.
  The CDI shown in reports is unchanged (D-050, D-112 stand).
- **Sudden Degradation Event:** a merge whose adjusted CDI is above the 97.5th percentile of the
  adjusted CDIs of all earlier measured merges. No MAD, so no floor is needed.
- **Reference without the merge itself** (review #2): merge i is judged with the fit on the measured
  merges before it (at most the oldest 200); a merge with no measured change uses those up to its time.
- **Gradually Degrading / Improving:** unchanged rule (±2 scaled MAD of past window means), applied
  to the adjusted CDI.
- Population, minimum (30 measured merges) and windows unchanged. A merge with no measured change
  is never sudden itself, including when it shares a timestamp with a measured merge (review minor).
- CLI results schema version becomes "2" (new column); an old `results.db` gives the
  delete-and-retrain message.

## 2. Custom rules: CON-18 / Spec 01 §7 contract, opt-in in the CLI

Authorities: CON-18 and FE-8 ("RuleBase interface", "validated with Python's ast module"),
D-012 (AST pre-validation only), D-122, D-236 (B′ output contract), Chapter 3 (input folder; a
pre-check, not a security boundary), Spec 01 §7 (allow-list). Where Spec 01 §7 (graphs on stdin)
and Chapter 3 (input folder) differ, Chapter 3 wins by the authority order.

- A rule file defines exactly one subclass of `ms_core.rules.RuleBase` with a string-literal
  `rule_id`, an optional `severity` literal and a `check(self, graph)` method returning findings
  (`ms_core.rules.finding(kind, value, message, file=None, line=None)`).
- `ast` pre-check: imports only from `ms_core.rules`, `re`, `fnmatch`, `collections`
  (incl. `collections.abc`), `itertools`, `math`, and from each only its own listed functions and
  constants (review #1: `fnmatch` re-exports `os`); a module may only be used as `module.name`; no relative imports; additionally rejects the
  names `__import__`, `eval`, `exec`, `compile`, `open`, `getattr`, `setattr`, `delattr`,
  `globals`, `locals`, `vars`, `breakpoint`, `input`, `exit`, `quit`, `help`, `memoryview`, any
  name starting with `__`, and any attribute starting with `_`. Hygiene, never called a sandbox.
- The child runs `python -I <runner> <input_dir>` (no `-S`, so `ms_core.rules` imports), empty
  environment, its own process group, output caps (1,000 findings per revision, 1 MiB), killed at
  the time limit. Output contract and identity unchanged (D-236).
- **CLI opt-in:** `msentinel analyze` runs custom rules only with `--run-custom-rules`; otherwise
  each configured rule is still validated and reported as "not run". Needs a D-row (FR16 default).

## 3. Other fixes

- TypeScript (Uzair: yes): a relative `.js` specifier that does not exist resolves to the same path
  with `.ts` or `.tsx`, and `.jsx` to `.tsx` (NodeNext); `.mjs`/`.cjs` map to `.mts`/`.cts`, which are
  not analysed (D-165), so they are not mapped. An existing exact file still wins (TypeScript itself
  would prefer the `.ts`). `import x = require("./m")` is extracted; `export import x = require(...)`
  is not (the grammar parses it as an alias).
- CI: `make venv` installs `evaluation/requirements.txt` (CI failed on pandas).
- Bot merges: CDI deltas measured on supported files only, as for human merges.
- README: install and usage. Wheelhouse: a build script; `ethernet_test.sh` also runs `retrain`;
  the offline rehearsal is run from the wheelhouse under `unshare -rn`.
