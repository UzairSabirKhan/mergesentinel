# Spec 01 — ms-core and the msentinel CLI (demo scope)

Status: REVIEWED 2026-12-07 (senior-engineer, staff-engineer and qa-engineer lenses; skills-guide checks). Values Uzair accepted on 2026-12-07 are marked **ACCEPTED**; values the review changed afterwards are marked **ACCEPTED (changed in review, confirmed 2026-12-07)**. Items marked **ACCEPTED** are values or rules that the decision log leaves open ("set after the pilot", "fixed in the SDD"). Each needs a yes, or a replacement, before the task that uses it starts.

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
- `ms-core` has no network-capable imports (CON-3, D-081). Two tests enforce this (D-081, D-195): a static scan of `ms_core`'s own imports against a fixed banned list (`socket`, `ssl`, `http`, `urllib`, `urllib3`, `ftplib`, `smtplib`, `poplib`, `imaplib`, `xmlrpc`, `socketserver`, `requests`, `httpx`, `aiohttp`, `websockets`, `grpc`), and a runtime test that installs a `sys.addaudithook` hook failing on any `socket.*` event while `msentinel analyze`, `policy check` and `retrain` run on a fixture. The runtime test also catches network use inside third-party dependencies. The report does not mention the tests (D-273). **ACCEPTED (changed in review, confirmed 2026-12-07)** (runtime test added).
- `ms-core` and `ms-cli` must install from a wheelhouse with every version pinned (CON-5). Pins (latest on PyPI 2026-12-07, each installed and imported on 3.14): tree-sitter 0.27.0, tree-sitter-python 0.25.0, tree-sitter-javascript 0.25.0, tree-sitter-typescript 0.23.2, xgboost 3.4.1, lizard 1.26.1, jscpd 5.4.3 (ships a native binary), numpy, scipy 1.18.1, scikit-learn 1.9.1, imbalanced-learn 0.14.2, pyyaml 6.0.4. Windows 11 wheels are not yet checked (V-13). New dependencies in the core or CLI need explicit approval (skills guide Part F #10): pyyaml, numpy, scipy, scikit-learn and imbalanced-learn are runtime dependencies; only scipy is in the log (D-134). jscpd's install route (PyPI 5.4.3, native binary) is Part F #2. Accepted for use on 2026-12-07; the decision log and tools list will be updated later.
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

Class and operation names follow CD-3, CD-4b and CD-5, converted to Python naming (`newViolations` → `new_violations`). Chapter 4 traces code to these classes, so the names must not drift:

| Class diagram | Python |
|---|---|
| ArchitectureAnalyzer (CD-4b) | `ms_core.domain.architecture.analyzer.ArchitectureAnalyzer` (`build_graph`, `update_graph`, `change_impact`) |
| PolicyEvaluator (CD-4b) | `ms_core.domain.policy.evaluator.PolicyEvaluator` (`violations`, `new_violations`) |
| PolicySet, Layer, AllowRule, DenyRule (CD-3) | `ms_core.domain.policy.policy_set` and `ms_core.domain.policy.ast` |
| DependencyGraph (CD-3) | `ms_core.domain.architecture.graph.DependencyGraph` (`fan_in`, `fan_out`) |
| CdiCalculator, RiskScorer, ReviewerSuggester, QualityClassifier, ChangeLabeller, ModelTrainer (CD-4b) | same names under `ms_core.domain.<area>` |
| AnalyzeChange, ValidatePolicy, TrainModel, RecordMerge (CD-4b) | `ms_core.usecases.*` |
| GitRepositoryPort, GitCliAdapter, ModelStorePort, ModelFileStore (CD-5) | `ms_core.ports.*`, `ms_core.adapters.*` |

Ownership (skills guide A1.5): Momin — Modules 5 and 7, Module 9 FE-1/2/3/5/8 (install, analyze, policy check, exit codes); Uzair — Modules 3, 4, 8, Module 9 FE-4/6/7 (retrain, shallow check, local storage). Each plan task names its owner.

## 4. Configuration — `ms-config.yaml` (CON-17, D-168, D-169)

Read from the default branch at the merge base. Missing file → defaults and built-in rules only (FR12.12). Errors are reported with line numbers and every analysis that does not need the invalid part still runs (FR12.13). A PR that changes the file or a listed policy file gets the changed files validated and reported, never applied (FR12.16).

| Key | Type | Default | Source |
|---|---|---|---|
| `policies` | list of repo-relative paths | `[]` | D-168 |
| `rules.default_deny_severity` | low/medium/high/critical | `high` **ACCEPTED** | D-182 (mockup shows high) |
| `rules.closed_layer_severity` | severity | `high` **ACCEPTED** | mockup M3 |
| `rules.excessive_coupling.max_fan_in` / `max_fan_out` | int | 20 / 15 **ACCEPTED** (mockup values; D-122 says after pilot) | D-122 |
| `rules.custom_rule_timeout_seconds` | int | 10 | FR12.11 |
| `custom_rules` | list of paths to Python files | `[]` **ACCEPTED key name** | D-236 |
| `risk_bands.medium/high/critical` | floats | 0.30 / 0.60 / 0.85 | D-048, D-189 |
| `summaries.enabled` | bool | false | D-255 |
| `teams.<name>.members` | list of GitHub logins and git emails | `{}` | D-170 |

Unknown keys and wrong types are C002 and ignored; YAML syntax errors are C001 with the line; a listed policy file that does not exist at the merge base is C003 (`policy file not found: <path>`). **ACCEPTED (changed in review, confirmed 2026-12-07)** (C003 added).

## 5. Architecture Policy Language (D-063, D-093, D-094, D-182, D-193, D-246)

D-193 deferred the full APL specification to the SDD; Chapter 3 did not include it. This section is that specification. Everything in it is **ACCEPTED** unless a D-row is cited.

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
- **Layer assignment:** a file belongs to the first layer, in declaration order across the policy set (files in `policies` order), whose pattern matches it. When files match more than one layer, the report lists warning W001 once per layer pair (`files match both 'core' and 'api'; 'core' was used`), because a broad layer declared first silently swallows a narrower one. **ACCEPTED (changed in review, confirmed 2026-12-07)** (W001 added). A file that matches no layer is unlayered and ignored unless a `deny` names its package (D-094).
- **Same-layer edges** are always allowed (D-094).
- **Closed layer:** a layer with at least one `allow` rule is closed. Each edge from it into another declared layer must have a matching `allow`; otherwise it is a violation of the implicit rule `closed:<layer>` with `rules.closed_layer_severity` (D-063).
- **`deny a -> b`:** a direct edge from a file in `a` to a file in `b` is a violation. `deny` beats `allow` (D-094).
- **`deny a -> package "p"`:** a file in `a` importing external package `p` is a violation. Package names are the import's top-level name as written: Python `import p.q` → `p`; JS/TS `'p/x'` → `p`, `'@s/p/x'` → `@s/p`. Distribution names are not resolved (D-193 item).
- **`deny a ->> b` (transitive):** for each new edge (u, v) at head, find the files in `a` that reach u (BFS backwards, u included) and the files in `b` reachable from v (BFS forwards, v included). If at least one such (file in `a`, file in `b`) pair is reachable at head and was not reachable at base, report one violation for the edge (u, v), naming one such pair as the example (D-094). **ACCEPTED (changed in review, confirmed 2026-12-07):** the first draft compared layer pairs, which misses a new forbidden path whenever any older a→…→b path existed.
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

- Built at a revision from file contents read through `GitRepositoryPort` (D-116), in bulk with one `git cat-file --batch` process rather than one `git show` per file (PER-10). Training replays 1,000+ commits, so `ArchitectureAnalyzer.update_graph(graph, rev, changed_paths)` re-parses only the changed files (D-104, "incremental graph"). Both paths must give the same graph; a test compares them. Nodes are repo-relative file paths of supported files, plus `package:<name>` nodes for external imports.
- Imports are extracted with Tree-sitter: Python `import`, `from … import` (relative included); JS/TS `import … from`, `export … from`, `require('x')` and `import('x')` with a string literal.
- Resolution: Python absolute modules are searched from the repository root and from `src/` (**ACCEPTED**); relative imports from the file's package; `x.py` before `x/__init__.py`. JS/TS relative specifiers try the path, then `.ts .tsx .js .jsx`, then `/index` with those extensions. No tsconfig aliases (D-097). Unresolved → package node.
- `DependencyGraph.fanIn(file)`, `fanOut(file)` count file nodes only (D-234).

### Built-in rules (D-122)

- `builtin:cycle`: a cycle between components that exists at head and not at base. **ACCEPTED:** a component is the directory containing the file. Severity `high` **ACCEPTED**. Edges whose source is a package barrel file (`__init__.py`, `index.js/.jsx/.ts/.tsx`) are left out of cycle detection: a parent package that re-exports its subpackages forms a directory cycle in most Python projects and would inflate the false-alarm rate measured for BO-2 (D-183). **ACCEPTED (changed in review, confirmed 2026-12-07).**
- `builtin:coupling`: a file whose fan-in or fan-out exceeds the configured limit at head and did not at base. Severity `medium` **ACCEPTED**.

### Change Impact Score (D-064, FR5.3)

**ACCEPTED formula** (deletion rule **ACCEPTED (changed in review, confirmed 2026-12-07)**): let C be the files changed between base and head. Dependents of files that still exist at head are found in the head graph; dependents of deleted files are found in the base graph, because nothing imports them at head. Direct dependents D1 are files with an edge into C; indirect dependents D2 are files that reach C in two or more steps (BFS over reversed edges), excluding C and D1. Affected modules are the distinct components of C ∪ D1 ∪ D2. Score = |D1 ∪ D2| ÷ (number of file nodes − |C|), 0 when the denominator is 0. Rounded to 3 decimals for display only.

## 7. Custom rules (D-223, D-236)

Each rule file defines a subclass of `RuleBase` with `rule_id` and `check(graph) -> list[Finding]`. Before running, the file is parsed with `ast` and rejected if it imports anything outside an allow-list (**ACCEPTED:** `ms_core.rules` and the standard library's `re`, `fnmatch`, `collections`, `itertools`, `math`) (CON-18). The CLI's LocalRuleRunner runs each rule once per analysis in a child process on the base and head graphs, under one time limit, and kills it on expiry; a timeout is reported and the analysis continues (FR12.11). Findings are kept if (rule_id, subject) is at head and not at base. The runner must work on Windows 11 (skills guide, Module 5): it starts the child with `subprocess.Popen([sys.executable, '-I', runner, rule_file])`, passes the graphs as JSON on stdin, and on expiry calls `Popen.kill()` (SIGKILL on Linux, TerminateProcess on Windows). It does not use the Unix-only `resource` module or `user=`. The AST allow-list and the child process are hygiene, not a sandbox; the residual risk (a rule can still read files the user can read) is stated in report §4.3 (CON-18).

## 8. CDI, Limited mode (Module 4)

- Deltas between base and head over the touched supported files (D-112):
  - ΔComplexity = summed cyclomatic complexity (Lizard, on source text) at head minus base.
  - ΔCoupling = summed fan-out of the touched files at head minus at base (D-112 "change in fan-out"). **ACCEPTED (changed in review, confirmed 2026-12-07):** the first draft used "new edges", which made ΔCoupling identical to the `new_edges` risk feature (two perfectly collinear features). `new_edges` stays a separate feature: the count of added edges, ignoring removed ones.
  - ΔDuplication = change in duplicated-line share of the touched files (jscpd). Scope is open (U-11); **ACCEPTED for the demo:** jscpd over the touched files' head and base snapshots, each in a temporary folder.
  - ΔArchViolations = number of new violating edges.
- Standardise each delta with stored mean and standard deviation from the repository's own early history (D-199): the first 50 recorded changes, computed during the training replay (D-263). Before a repository has 50 recorded changes, the CDI is shown as "unavailable until retrain" with the raw deltas (**ACCEPTED (changed in review, confirmed 2026-12-07)**; D-199 named the demo repository only). Clip to ±3, floor each standard deviation (1 edge for ΔArchViolations; **ACCEPTED:** 1.0 for complexity, 1 edge for coupling, 0.01 for duplication share).
- Limited-mode weights 0.2500 / 0.3125 / 0.1875 / 0.2500 for complexity / coupling / duplication / violations (D-199), labelled "provisional" wherever shown.
- Merge records: each recorded integration commit stores its deltas and CDI; rolling windows of 7, 30 and 90 days plus a change-count window (**ACCEPTED:** 50 changes) (D-053, D-114). Degradation states use median/MAD of per-window velocity with k fixed on training repositories (D-114); until that run exists, **ACCEPTED** k = 2.

## 9. Risk (Module 3)

### 9.1 Features (feature schema v1) — **ACCEPTED list; Uzair to confirm**

All from the (base, head) pair and `git log` only (D-117, CON-8, D-240). Every time-based feature is measured relative to the base commit's committer date, never the wall clock, so training replay, live scoring and the CLI give the same value (REL-5, D-240). The author follows D-243 (squash: commit author; merge commit: author of merge^2; rebase: each commit's author; live: head commit author), through `.mailmap`.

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
2. Label (D-100): SZZ-inspired — blame the lines each fix deleted or changed at the fix's parent with `git blame -w -M -C`, keep introducers with ≥ 3 non-blank changed lines (D-043); revert-based — a change reverted within 14 days (D-042). Positive if either fires; confidence high if both. Only bugs fixed within window W count (D-099). **ACCEPTED** W = 365 days until the pilot measures the delay distribution.
3. Temporal split (D-107): train on changes merged by T − W, validation window next, test after T excluding the last W. **ACCEPTED** validation window = the last 20% of the labelled period before T − W.
4. Minimum history (FR14.6, D-180): **ACCEPTED** at least 30 positives in training and 10 in validation; otherwise keep the current model and record the counts.
5. SMOTE on the training split only (D-044), with `k_neighbors = min(5, positives − 1)`; with fewer than 2 training positives the run stops as "insufficient history" before SMOTE; XGBoost with a fixed seed; Platt on un-resampled validation margins with smoothed targets (D-133, D-253). Uncalibrated if too few validation positives, no convergence, or A ≤ 0; saved but never activated (D-242).
6. Global importance = mean absolute TreeSHAP on validation (D-181). Save model, calibration, schema version and manifest (D-109); switch the active model atomically (D-217); record the training run (FR14.10).
7. Record each replayed integration commit without a merge record (D-263), with its Limited-mode CDI.
8. Call `cancelled()` after labelling, during replay and before saving; stop without saving when true (D-249).

The bundled baseline is trained the same way on the evaluation repositories (D-185) and must ship calibrated (D-242). Which repositories train the bundled baseline is open: **ACCEPTED** flask, requests, express, axios, all at a pinned snapshot, with httpx excluded (D-185).

## 10. Reviewers and quality

- Reviewers (Module 7, D-120): authors of earlier changes to the touched files, ranked by count then most recent change, top 3 **ACCEPTED**; the change's own author and bot accounts (`[bot]` in the name) are excluded (**ACCEPTED (changed in review, confirmed 2026-12-07)**); the CLI shows git emails (D-184).
- PR Quality Category (D-121, FR12.17): worst of three bands — risk band (Low/Medium → High quality; High → Medium; Critical → Low) **ACCEPTED mapping**; CDI delta relative to the repository's history (below 75th percentile → High, 75–95th → Medium, above → Low **ACCEPTED**; percentiles over all recorded Limited-mode CDI values of the repository, so the band exists exactly when the CDI does (≥ 50 recorded changes, §8) — **ACCEPTED (changed in review, confirmed 2026-12-07)**); highest new violation severity (none/low → High, medium/high → Medium, critical → Low **ACCEPTED**). A band that cannot be computed (no CDI yet) is left out and the category is the worst of the remaining bands; the report names the missing band (**ACCEPTED (changed in review, confirmed 2026-12-07)**).

## 11. The `msentinel` command (FR16.x, D-184, D-197, D-247)

| Command | Behaviour | Exit |
|---|---|---|
| `msentinel analyze [--base <branch>] [--model-dir <path>]` | Analyse the current branch against its merge base with the default branch from `origin/HEAD`. Committed changes only; warn on uncommitted. Print risk + top-3, Change Impact Score, new violations, CDI deltas (Limited, "provisional"), reviewers, quality category, config errors. Store the result in SQLite. No commits beyond the merge base: print "no changes to analyse". | 0 / 1 / 2 |
| `msentinel policy check <file>` | Parse and check the file as part of the working copy's policy set (D-246); print each error with its line. | 0 valid, 1 errors, 2 unreadable |
| `msentinel retrain [--model-dir <path>]` | Train from the local clone (§9.3) and print model type, labelled count against the minimum, calibration status (with the reason if uncalibrated, D-253) and model age. | 0 / 2 |
| any, on a shallow clone (`analyze`, `retrain`) | Refuse and explain that full history is needed (FR16.8). | 2 |

Storage: `.git/mergesentinel/` via `git rev-parse --git-common-dir` (D-197).

## 12. Acceptance tests and traceability

Every FR in §1 has at least one automated test. ATC IDs are assigned when the Chapter 5 convention is chosen (skills guide Part F #5); until then the test function names below are the reference.

| FR / NFR | Test (package: test name) | Plan |
|---|---|---|
| FR16.6, FR8.2 | ms-cli: `test_policy_check_m8_reports_E001_E002_E003_exit_1`, `test_policy_check_valid_exit_0`, `test_policy_check_unreadable_exit_2` | 01 |
| FR12.15 | ms-cli: `test_policies_read_at_merge_base_not_head` | 01 |
| FR12.16 | ms-cli: `test_changed_policy_file_validated_reported_not_applied` | 01 |
| FR12.12 | ms-core: `test_missing_config_uses_defaults_and_builtins` | 01 |
| FR12.13 | ms-core: `test_config_error_has_line_and_other_analyses_complete` | 01 |
| FR16.1, FR12.2 | ms-cli: `test_analyze_reports_closed_layer_violation`, `test_existing_edge_not_reported` | 01 |
| D-094 transitive | ms-core: `test_transitive_deny_new_path_flagged`, `test_transitive_deny_existing_path_not_flagged`, `test_transitive_deny_new_pair_beside_old_path_flagged` | 01 |
| FR16.5 | ms-cli: `test_exit_1_on_new_violation`, `test_exit_0_without`, `test_exit_2_on_error` | 01 |
| FR16.10 | ms-cli: `test_uncommitted_changes_warning` | 01 |
| FR16.11 | ms-cli: `test_default_branch_from_origin_head`, `test_base_override`, `test_no_origin_head_exit_2` | 01 |
| FR16.8 | ms-cli: `test_shallow_clone_refused_exit_2` (analyze and retrain) | 01 / 03 |
| REL-5 | ms-cli: `test_analyze_twice_identical_output`; ms-core: `test_full_and_incremental_graph_equal` | 01 |
| REL-7, FR16.9, CON-3 | ms-core: `test_core_imports_no_network_modules`; ms-cli: `test_commands_open_no_socket` (audit hook) | 01 |
| FR12.11 | ms-cli: `test_custom_rule_timeout_reported_analysis_continues` | 02 |
| FR12.17 | ms-core: `test_quality_category_worst_of_bands` (decision-table cases), `test_quality_category_missing_cdi_band` | 02 |
| FR16.3 | ms-cli: `test_cli_cdi_limited_mode_only` | 02 |
| FR16.4 | ms-cli: `test_results_stored_in_git_common_dir_sqlite`, `test_model_dir_override` | 02 |
| FR14.4 | ms-core: `test_baseline_used_without_repository_model` | 02 |
| D-240, D-241 | ms-core: `test_training_live_feature_parity`, `test_bundled_baseline_schema_and_calibration` | 02 / 03 |
| FR14.5 | ms-core: `test_szz_and_revert_labelling`, `test_label_confidence_union` | 03 |
| FR14.6, FR16.7 | ms-cli: `test_retrain_insufficient_history_keeps_baseline_prints_counts` | 03 |
| FR14.7 | ms-core: `test_uncalibrated_when_few_validation_positives`, `test_uncalibrated_when_A_not_positive` | 03 |
| FR14.8 | ms-core: `test_global_importance_saved_with_model` | 03 |
| FR14.9 | ms-core: `test_failed_training_keeps_current_model`, `test_cancelled_training_saves_nothing` | 03 |
| FR14.10 | ms-core: `test_training_run_recorded` | 03 |
| FR13.1–FR13.4 | ms-core: `test_record_merge_walks_first_parent_and_records_deltas`, `test_rebase_merge_recorded_per_commit`, `test_erosion_ledger_introduced_and_resolved`, `test_degradation_state_reclassified` | 03 |
| PER-10 | manual timed run of `msentinel analyze` on encode/httpx on the defense machine | 02 |

Fixtures: repositories are built by a helper that fixes author, committer and dates (`GIT_AUTHOR_DATE`, `GIT_COMMITTER_DATE`) so that time-based features and REL-5 comparisons are reproducible.

## 13. Status of the proposed values

All values in this spec were accepted by Uzair on 2026-12-07, including the changes made by the review (runtime no-socket test, C003, W001, corrected transitive deny, barrel files out of cycle detection, deletion rule for the Change Impact Score, ΔCoupling as change in fan-out, CDI standardisation and percentile history, SMOTE guard, reviewer exclusions, missing-band rule). The new runtime dependencies and jscpd's PyPI route are accepted for use; logging them is deferred. Still open: the ATC naming convention (§12).
