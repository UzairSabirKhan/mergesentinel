# Spec 01 — ms-core and the msentinel CLI (demo scope)

Status: DRAFT for review by Uzair and Momin. Items marked **PROPOSED** are values or rules that the decision log leaves open ("set after the pilot", "fixed in the SDD"). Each needs a yes, or a replacement, before the task that uses it starts.

Sources: decision log (D-rows), MergeSentinel_Chap12.pdf (FR, NFR and CON IDs), Chapter 3 design (CD-1 to CD-5, SQ-1 to SQ-15). Where this spec and those sources disagree, the log wins and this spec is corrected.

## 1. Scope

This spec covers the offline half of the demo (D-198): everything the `msentinel` command needs, and the core use cases the hosted platform will later call.

| In this spec | FRs |
|---|---|
| Analyze a branch offline: violations, Change Impact Score, CDI (Limited), risk, reviewers, quality category | FR16.1–FR16.5, FR16.9–FR16.11, FR12.2, FR12.11–FR12.13, FR12.15–FR12.17 |
| Validate a policy file | FR16.6, FR8.2 (same checks) |
| Retrain offline; baseline until a repository model exists | FR16.7, FR14.4–FR14.10 |
| Refuse shallow clones | FR16.8 |
| Record merged changes (core use case; hosted trigger in Spec 02) | FR13.1–FR13.4 |

Out of scope here: webhooks, PostgreSQL, Celery, Clerk, GitHub API, the dashboard (Specs 02 and 03); Gemini and SonarQube adapters (deferred by D-198); Module 7 is in scope only as the git-history reviewer list the CLI prints (FE-2 of Module 9).

## 2. Global constraints

- Python 3.14 for every package (CON-1, D-144). Verified 2026-12-07: CPython 3.14.6 via uv.
- `ms-core` has no network-capable imports (CON-3, D-081). A test enforces this (D-081, D-195); the report does not mention the test (D-273).
- `ms-core` and `ms-cli` must install from a wheelhouse with every version pinned (CON-5). Pins (latest on PyPI 2026-12-07, each installed and imported on 3.14): tree-sitter 0.27.0, tree-sitter-python 0.25.0, tree-sitter-javascript 0.25.0, tree-sitter-typescript 0.23.2, xgboost 3.4.1, lizard 1.26.1, jscpd 5.4.3 (ships a native binary), numpy, scipy 1.18.1, scikit-learn 1.9.1, imbalanced-learn 0.14.2, pyyaml 6.0.4. Windows 11 wheels are not yet checked (V-13).
- git only, never the GitHub API, for history, contents, diffs and blame (CON-8). The core runs only local, read-only git commands (D-200).
- Models as XGBoost JSON, calibration as JSON, never pickle (CON-11). Each model records its feature-schema version (D-197); a mismatch falls back to the bundled baseline and records "retraining needed" (D-241).
- Only `.py`, `.js`, `.jsx`, `.ts`, `.tsx` files are analysed, with the grammar mapping of D-165.
- Determinism: same repository state and policies → identical violations and Change Impact Score; same data and seed → identical model (REL-5).
- CLI exit codes: 0 = success or no new violations, 1 = new violations (`analyze`) or invalid file (`policy check`), 2 = error (D-184).

## 3. Package layout (D-195)

```
backend/ms-core/src/ms_core/
  domain/      architecture/ policy/ risk/ debt/ reviewers/ quality/   (pure logic)
  ports/       git.py model_store.py result_store.py summary.py coverage.py custom_rule.py
  usecases/    analyze_change.py validate_policy.py train_model.py record_merge.py
  adapters/    git_cli.py model_files.py                                  (network-free, shared)
  baseline/    model.json calibration.json schema.json                    (bundled)
backend/ms-cli/src/ms_cli/
  main.py (argparse), sqlite_store.py, null_summary.py, null_coverage.py, local_rule_runner.py
```

Class and operation names follow CD-3, CD-4b and CD-5. Where this spec names a function that the class diagrams do not have, the spec says so.

## 4. Configuration — `ms-config.yaml` (CON-17, D-168, D-169)

Read from the default branch at the merge base. Missing file → defaults and built-in rules only (FR12.12). Errors are reported with line numbers and every analysis that does not need the invalid part still runs (FR12.13). A PR that changes the file or a listed policy file gets the changed files validated and reported, never applied (FR12.16).

| Key | Type | Default | Source |
|---|---|---|---|
| `policies` | list of repo-relative paths | `[]` | D-168 |
| `rules.default_deny_severity` | low/medium/high/critical | `high` **PROPOSED** | D-182 (mockup shows high) |
| `rules.closed_layer_severity` | severity | `high` **PROPOSED** | mockup M3 |
| `rules.excessive_coupling.max_fan_in` / `max_fan_out` | int | 20 / 15 **PROPOSED** (mockup values; D-122 says after pilot) | D-122 |
| `rules.custom_rule_timeout_seconds` | int | 10 | FR12.11 |
| `custom_rules` | list of paths to Python files | `[]` **PROPOSED key name** | D-236 |
| `risk_bands.medium/high/critical` | floats | 0.30 / 0.60 / 0.85 | D-048, D-189 |
| `summaries.enabled` | bool | false | D-255 |
| `teams.<name>.members` | list of GitHub logins and git emails | `{}` | D-170 |

Unknown keys are reported as errors (code C002) and ignored. YAML syntax errors are C001 with the line.

## 5. Architecture Policy Language (D-063, D-093, D-094, D-182, D-193, D-246)

D-193 deferred the full APL specification to the SDD; Chapter 3 did not include it. This section is that specification. Everything in it is **PROPOSED** unless a D-row is cited.

### 5.1 Grammar (EBNF)

```
file        = { line } ;
line        = [ statement ] [ comment ] newline ;
comment     = "#" { any-char-except-newline } ;
statement   = layer-decl | allow-rule | deny-rule ;
layer-decl  = "layer" name "=" pattern { "," pattern } ;
allow-rule  = "allow" name "->" name ;
deny-rule   = "deny" name ( "->" | "->>" ) target [ "severity" severity ] ;
target      = name | "package" string ;
pattern     = string ;
severity    = "low" | "medium" | "high" | "critical" ;
name        = letter { letter | digit | "_" | "-" } ;
string      = '"' { any-char-except-quote-or-newline } '"' ;
```

One statement per line (D-182). Keywords are lower case. `->>` is allowed only in `deny` (D-063). Several patterns per layer (the `,` list) is an extension proposed here so that one layer can cover two folders.

### 5.2 Meaning

- **Globs:** repo-relative, `/` separators, case-sensitive. `*` matches within one path segment, `**` matches zero or more segments, `?` one character.
- **Layer assignment:** a file belongs to the first layer, in declaration order across the policy set, whose pattern matches it. A file that matches no layer is unlayered and ignored unless a `deny` names its package (D-094).
- **Same-layer edges** are always allowed (D-094).
- **Closed layer:** a layer with at least one `allow` rule is closed. Each edge from it into another declared layer must have a matching `allow`; otherwise it is a violation of the implicit rule `closed:<layer>` with `rules.closed_layer_severity` (D-063).
- **`deny a -> b`:** a direct edge from a file in `a` to a file in `b` is a violation. `deny` beats `allow` (D-094).
- **`deny a -> package "p"`:** a file in `a` importing external package `p` is a violation. Package names are the import's top-level name as written: Python `import p.q` → `p`; JS/TS `'p/x'` → `p`, `'@s/p/x'` → `@s/p`. Distribution names are not resolved (D-193 item).
- **`deny a ->> b` (transitive):** at head, for each new edge (u, v), run BFS backwards from u and forwards from v over the file graph. If some file in `a` reaches some file in `b` through (u, v), and that layer pair had no such path at base, report one violation for that new edge (D-094).
- **Only new violations** are reported: a violation's identity is (rule id, source file, target file) for edges, or (rule id, cycle members) for cycles. It is reported only if the identity is present at head and absent at base (D-063, D-236).
- **Policy set:** every file listed in `policies` forms one namespace (D-246).

### 5.3 Error catalogue (used by `policy check`, the validator and the report)

| Code | Kind | Example message |
|---|---|---|
| E001 | syntax | `invalid severity 'urgent' — expected low, medium, high or critical` |
| E002 | semantic | `conflicting rules — allow and deny both declared for edge -> data (see line 11)` |
| E003 | semantic | `undeclared layer 'cache'` |
| E004 | semantic | `duplicate layer 'api' (also declared in policies/base.apl:3)` |

E001–E003 match mockup M8. `->>` in an `allow` rule is an E001 syntax error (`'->>' is only valid in deny rules`).

## 6. Dependency graph (Module 5)

- Built at a revision from file contents read through `GitRepositoryPort` (D-116). Nodes are repo-relative file paths of supported files, plus `package:<name>` nodes for external imports.
- Imports are extracted with Tree-sitter: Python `import`, `from … import` (relative included); JS/TS `import … from`, `export … from`, `require('x')` and `import('x')` with a string literal.
- Resolution: Python absolute modules are searched from the repository root and from `src/` (**PROPOSED**); relative imports from the file's package; `x.py` before `x/__init__.py`. JS/TS relative specifiers try the path, then `.ts .tsx .js .jsx`, then `/index` with those extensions. No tsconfig aliases (D-097). Unresolved → package node.
- `DependencyGraph.fanIn(file)`, `fanOut(file)` count file nodes only (D-234).

### Built-in rules (D-122)

- `builtin:cycle`: a cycle between components that exists at head and not at base. **PROPOSED:** a component is the directory containing the file. Severity `high` **PROPOSED**.
- `builtin:coupling`: a file whose fan-in or fan-out exceeds the configured limit at head and did not at base. Severity `medium` **PROPOSED**.

### Change Impact Score (D-064, FR5.3)

**PROPOSED formula:** let C be the files changed between base and head. Direct dependents D1 are files with an edge into C; indirect dependents D2 are files that reach C in two or more steps (BFS over reversed edges), excluding C and D1. Affected modules are the distinct components of C ∪ D1 ∪ D2. Score = |D1 ∪ D2| ÷ (number of file nodes − |C|), 0 when the denominator is 0. Rounded to 3 decimals for display only.

## 7. Custom rules (D-223, D-236)

Each rule file defines a subclass of `RuleBase` with `rule_id` and `check(graph) -> list[Finding]`. Before running, the file is parsed with `ast` and rejected if it imports anything outside an allow-list (**PROPOSED:** `ms_core.rules` and the standard library's `re`, `fnmatch`, `collections`, `itertools`, `math`) (CON-18). The CLI's LocalRuleRunner runs each rule once per analysis in a child process on the base and head graphs, under one time limit, and kills it on expiry; a timeout is reported and the analysis continues (FR12.11). Findings are kept if (rule_id, subject) is at head and not at base.

## 8. CDI, Limited mode (Module 4)

- Deltas between base and head over the touched supported files (D-112):
  - ΔComplexity = summed cyclomatic complexity (Lizard, on source text) at head minus base.
  - ΔCoupling = new dependency edges whose source is a touched file (D-112 allows "change in fan-out or new edges"; **PROPOSED:** new edges).
  - ΔDuplication = change in duplicated-line share of the touched files (jscpd). Scope is open (U-11); **PROPOSED for the demo:** jscpd over the touched files' head and base snapshots, each in a temporary folder.
  - ΔArchViolations = number of new violating edges.
- Standardise each delta with stored mean and standard deviation from the repository's own early history (D-199), clip to ±3, floor each standard deviation (1 edge for ΔArchViolations; **PROPOSED:** 1.0 for complexity, 1 edge for coupling, 0.01 for duplication share).
- Limited-mode weights 0.2500 / 0.3125 / 0.1875 / 0.2500 for complexity / coupling / duplication / violations (D-199), labelled "provisional" wherever shown.
- Merge records: each recorded integration commit stores its deltas and CDI; rolling windows of 7, 30 and 90 days plus a change-count window (**PROPOSED:** 50 changes) (D-053, D-114). Degradation states use median/MAD of per-window velocity with k fixed on training repositories (D-114); until that run exists, **PROPOSED** k = 2.

## 9. Risk (Module 3)

### 9.1 Features (feature schema v1) — **PROPOSED list; Uzair to confirm**

All from the (base, head) pair and `git log` only (D-117, CON-8, D-240):

| Feature | Definition |
|---|---|
| `lines_added`, `lines_deleted` | numstat over supported files |
| `files_touched` | supported files changed |
| `delta_complexity`, `delta_coupling`, `delta_duplication` | raw deltas from §8 (D-105) |
| `change_impact` | §6 score |
| `new_edges` | count of new dependency edges (D-122: reported as a feature) |
| `author_prior_changes` | first-parent changes by this author before base (D-243 identity via .mailmap) |
| `author_recent_changes` | same, last 90 days before base |
| `file_prior_changes` | mean prior changes to the touched files |
| `file_distinct_authors` | mean distinct authors of the touched files |
| `file_age_days` | mean days since each touched file's last change |

No violation features (D-098). Training and live scoring use the same function; a parity test is mandatory (D-240).

### 9.2 Scoring

`RiskScorer.score(features, model, riskBands)`: booster margin → Platt σ(A·margin + B) → probability; band by `risk_bands`; top-3 contributions from `predict(pred_contribs=True)` on the margin, never called probability points (D-085). Only Active, calibrated models score (D-242). No repository model → bundled baseline (FR14.4).

### 9.3 Training (`TrainModel.execute(run, cancelled)`, D-251)

1. Mine first-parent integration commits (D-082). Bug fixes from commit messages: keywords of D-043 or `fixes #N`, excluding messages starting with `Revert` (D-101).
2. Label (D-100): SZZ-inspired — blame the lines each fix deleted or changed at the fix's parent with `git blame -w -M -C`, keep introducers with ≥ 3 non-blank changed lines (D-043); revert-based — a change reverted within 14 days (D-042). Positive if either fires; confidence high if both. Only bugs fixed within window W count (D-099). **PROPOSED** W = 365 days until the pilot measures the delay distribution.
3. Temporal split (D-107): train on changes merged by T − W, validation window next, test after T excluding the last W. **PROPOSED** validation window = the last 20% of the labelled period before T − W.
4. Minimum history (FR14.6, D-180): **PROPOSED** at least 30 positives in training and 10 in validation; otherwise keep the current model and record the counts.
5. SMOTE on the training split only (D-044); XGBoost with a fixed seed; Platt on un-resampled validation margins with smoothed targets (D-133, D-253). Uncalibrated if too few validation positives, no convergence, or A ≤ 0; saved but never activated (D-242).
6. Global importance = mean absolute TreeSHAP on validation (D-181). Save model, calibration, schema version and manifest (D-109); switch the active model atomically (D-217); record the training run (FR14.10).
7. Record each replayed integration commit without a merge record (D-263), with its Limited-mode CDI.
8. Call `cancelled()` after labelling, during replay and before saving; stop without saving when true (D-249).

The bundled baseline is trained the same way on the evaluation repositories (D-185) and must ship calibrated (D-242). Which repositories train the bundled baseline is open: **PROPOSED** flask, requests, express, axios, all at a pinned snapshot, with httpx excluded (D-185).

## 10. Reviewers and quality

- Reviewers (Module 7, D-120): authors of earlier changes to the touched files, ranked by count then most recent change, top 3 **PROPOSED**; the CLI shows git emails (D-184).
- PR Quality Category (D-121, FR12.17): worst of three bands — risk band (Low/Medium → High quality; High → Medium; Critical → Low) **PROPOSED mapping**; CDI delta relative to the repository's history (below 75th percentile → High, 75–95th → Medium, above → Low **PROPOSED**); highest new violation severity (none/low → High, medium/high → Medium, critical → Low **PROPOSED**).

## 11. The `msentinel` command (FR16.x, D-184, D-197, D-247)

| Command | Behaviour | Exit |
|---|---|---|
| `msentinel analyze [--base <branch>] [--model-dir <path>]` | Analyse the current branch against its merge base with the default branch from `origin/HEAD`. Committed changes only; warn on uncommitted. Print risk + top-3, Change Impact Score, new violations, CDI deltas (Limited, "provisional"), reviewers, quality category, config errors. Store the result in SQLite. No commits beyond the merge base: print "no changes to analyse". | 0 / 1 / 2 |
| `msentinel policy check <file>` | Parse and check the file as part of the working copy's policy set (D-246); print each error with its line. | 0 valid, 1 errors, 2 unreadable |
| `msentinel retrain [--model-dir <path>]` | Train from the local clone (§9.3) and print model type, labelled count against the minimum, calibration status (with the reason if uncalibrated, D-253) and model age. | 0 / 2 |
| any, on a shallow clone (`analyze`, `retrain`) | Refuse and explain that full history is needed (FR16.8). | 2 |

Storage: `.git/mergesentinel/` via `git rev-parse --git-common-dir` (D-197).

## 12. Acceptance tests (end to end)

1. `policy check` on the mockup-M8 file reports E001 at line 14, E002 at line 12 and E003 at line 13, and exits 1.
2. On a fixture repository with `allow api -> service`, a branch that adds `api → data` reports one `closed:api` violation; the same edge already present at base reports none.
3. `deny edge ->> data` flags a branch whose new edge creates the first edge→…→data path, and does not flag a new edge on an existing path.
4. `analyze` with networking disabled completes (REL-7); `ms_core` imports no network module.
5. Analysing the same fixture twice gives identical output (REL-5).
6. A custom rule that sleeps past the limit is reported as timed out and the analysis exits normally (FR12.11).
7. `retrain` on a fixture with too few positives keeps the baseline and prints the counts (FR14.6); on encode/httpx it either activates a calibrated model or reports why not (V-21).
8. A shallow clone is refused with exit 2 (FR16.8).

## 13. Open questions (need answers before the named section is built)

1. §5 APL: accept the grammar, glob rules, first-match layer assignment, the `,` pattern list and E001 for `->>` in `allow`?
2. §6: component = directory, built-in severities, Change Impact Score formula, `src/` as a Python search root?
3. §8: ΔCoupling as new edges; std floors; change-count window 50; k = 2 until the pooled run?
4. §9.1 feature list; §9.3 W = 365, minimum 30/10 positives, validation = last 20%, baseline training repositories.
5. §10 band mappings for the quality category; top-3 reviewers.
6. §7 import allow-list for custom rules, and the `custom_rules` key name.
