# Plan 03: full analysis in the core and the CLI (design)

Status: approved by Uzair 2026-12-10 (answers in section 10).
Authority: `01_DECISION_LOG — MergeSentinel.md` (D-rows) > Chapter 3 (`Chapter3_MergeSentinel.docx`,
"SDD") > this document. Where this document adds detail, it says **[call]** (mine, correctable)
or **[Uzair]** (decided in conversation on 2026-12-10).

## 1. Intent

The demo on 2026-12-14 counts working FRs (D-191, D-198). The core can already analyse
architecture (Plan 01) and train a risk model (Plans 02 and v2). Plan 03 turns that into the
full analysis the SDD describes: one `AnalyzeChange` that returns the whole governance report
(risk, Change Impact Score, new violations, CDI delta, PR Quality Category), the merge history
behind CDI, degradation and erosion, `msentinel retrain`, and the CLI's SQLite storage. Both
the CLI (this plan) and the hosted pipeline (Plan 04) render the same result, so the CLI prints
"the same results as the governance report except the AI summary" (FR16.1).

Plan 03 covers Uzair's and Momin's modules alike: they pair on one machine **[Uzair]**.

## 2. Goals, non-goals, anti-goals

**Goals: the core and CLI side of the demo FRs (D-198) that are not done yet**

- FR12.11 custom rules with a time limit (D-124, D-216, D-223; CustomRulePort, LocalRuleRunner).
- FR12.17 PR Quality Category (D-121).
- FR5.2 content in the report: calibrated risk, band, top-3 contributions (D-085, D-127).
- FR5.4 content: CDI delta in Limited mode with its components (D-050, D-056, D-112, D-199).
- FR13.1–FR13.4 merge recording through training (D-248, D-263, D-264): per-merge deltas and
  Limited-mode CDI, violation-edge ledger, velocity and erosion per layer pair, rolling windows
  and degradation state.
- FR14.4–FR14.10 through `msentinel retrain`: baseline until a calibrated repository model is
  active, training-run record, failed run keeps the current model.
- FR16.2–FR16.4, FR16.7 and the rest of FR16: report printed by `analyze`, SQLite storage in
  `.git/mergesentinel/`, `retrain` (refused in a shallow clone, FR16.8).
- E005: a `deny` from a layer to itself.

**Non-goals (after 2026-12-14) [Uzair]:** reviewer suggestions (Module 7; the report's
reviewers are an empty list), the transitive-deny speed fix, NodeNext `.js` → `.ts`
resolution, full-mode CDI and coverage (no SonarQube in the CLI, FR16.3), the hosted adapters
(PostgresResultStore, IsolatedRuleRunner: Plan 04), dashboard screens (Plan 05), fitted CDI
weights (D-111/D-134: post-demo pooled run).

**Anti-goals**

- A CLI report that differs from what the hosted comment would show for the same change.
- Any network use in `ms-core` or `ms-cli` (CON-3, FR16.9); the custom-rule child process is
  outside the core but must not be given network access by us either (D-216 residual risk stated).
- A score shown from an uncalibrated model, or from a model whose feature schema differs (D-241, D-242).
- `analyze` silently recording merges: CLI history is as current as the last retrain (D-263) **[Uzair]**.

## 3. Constraints (fixed by the log or the SDD)

- Hexagonal core; ports in CD-5: GitRepositoryPort, ModelStorePort, ResultStorePort,
  SummaryPort, CoveragePort, CustomRulePort (D-200, D-223). CLI adapters: GitCliAdapter,
  ModelFileStore, SqliteResultStore, NullSummary, NullCoverage, LocalRuleRunner.
- Use-case and service names and operations from CD-4b: AnalyzeChange, RecordMerge,
  TrainModel, ArchitectureAnalyzer, PolicyEvaluator (`erosion(history)`), RiskScorer
  (`features(...)`, `score(features, model, riskBands)`), CdiCalculator (`deltas`, `compute`,
  `degradationState(history)`), QualityClassifier. ReviewerSuggester exists in the SDD but is
  deferred.
- ResultStorePort: `saveReport()`, `saveMerge()`, `saveTrainingRun()`, `history(window)`,
  `lastRecordedCommit()`, `findMerge(revision)` (CD-5, D-248).
- CLI database = SDD Table 3.31: reports, report_violations, merge_records, merge_cdi,
  cdi_parameters, violation_edges, erosion_states, training_runs, risk_models, meta. Text IDs,
  JSON as text, ISO-8601 UTC times, `PRAGMA foreign_keys = ON` per connection, partial unique
  indexes as in 3.5.5. File: `.git/mergesentinel/results.db`; models in
  `.git/mergesentinel/models/` (D-197), `--model-dir` overrides both.
- The active model is the `risk_models` row with status `active`, one by partial unique index,
  switched in one transaction (D-267) **[Uzair: conform]**.
- Merge history comes only from TrainModel's replay; `analyze` reads it and never records
  (D-263) **[Uzair: follow]**. SDD AD-10/SQ-12: the replay records each integration commit that
  has no merge record yet, with its Limited-mode CDI.
- One combined AnalyzeChange result **[Uzair]**; it is the SDD's GovernanceReport.
- CDI: Limited mode only in the CLI; provisional weights 0.2500 / 0.3125 / 0.1875 / 0.2500 for
  complexity / coupling / duplication / architecture violations, kept unrounded, labelled
  provisional; z-scores clipped to ±3; SD floors; violations floor 1 edge (D-199).
- Contributions on the raw margin, top 3 by absolute value with direction (D-085).
- Exit codes 0 / 1 / 2 (D-184); argparse only (D-131); every dependency from the wheelhouse.
- Policies and config from the default branch at the merge base (FR12.15).
- PER-9: httpx training ≤ 20 min; PER-10: `analyze` ≤ 5 min. Both are measured, not assumed.

## 4. Approaches

| Choice | Options | Picked |
|---|---|---|
| Where merge history comes from | A: `analyze` records on demand; B: only `retrain` records (D-263) | B, to follow D-263 **[Uzair]**. A contradicted a FINAL row and the SDD's AD-10/SQ-12. |
| Core result shape | One AnalyzeChange returning the full report; or separate use cases composed per driver | One AnalyzeChange **[Uzair]**: FR16.1 needs identical output, and one composition guarantees it. |
| Active model | `ACTIVE` pointer file (Plan 02 as built); or SQLite `risk_models` row (D-267) | SQLite row, to conform to D-267 **[Uzair]**. |

## 5. Decided values **[Uzair: approved 2026-12-10]**

| Item | Value |
|---|---|
| CDI standardisation reference | Mean and SD of each raw delta over the oldest 200 recorded merges (all if fewer), stored once in `cdi_parameters`; later CDIs use them |
| SD floors | Complexity 1 (CCN), coupling 1 (edge), duplication 0.001 (share), violations 1 (edge, D-199) |
| Risk band → quality band | Low → good; Medium → fair; High or Critical → poor |
| CDI band | This change's CDI against the recorded Limited-mode CDIs: ≤ median → good; ≤ 90th percentile → fair; above → poor |
| Violation band | No new violations → good; only low/medium → fair; any high/critical → poor |
| PR Quality Category | Worst of the three: good → `high`, fair → `medium`, poor → `low` (SDD stores `low`/`medium`/`high`; shown as "High / Medium / Low Quality") |
| Sudden Degradation Event | The merge itself has a CDI above median + 2.5 × scaled MAD of the recorded merges' CDIs (Leys et al. 2013); only merges with a measured change count (see §11) |
| Gradually Degrading / Improving | The window's mean CDI is more than 2 scaled MADs above / below the median of the same window's mean over past positions; otherwise Stable (was 1; changed at final review) |
| Scaled MAD | MAD × 1.4826 (assumption stated to Uzair, not contradicted) |
| Windows | 7, 30, 90 days and the last 50 changes **[call: the change count]**; default shown: 30 days |
| Erosion per layer pair and window | Flow = introduced − resolved violating edges in the window: > 0 Eroding, < 0 Recovering, 0 Stable; thresholds overridable in `ms-config.yaml` |

## 6. Design

### 6.1 The report (`GovernanceReport`, core)

AnalyzeChange (CD-4b) keeps its name and returns a `GovernanceReport` that extends today's
`ArchitectureResult` fields with: `risk: RiskAssessment` (probability, band, top-3
contributions as (feature, value, contribution), model version, feature-schema version, model
kind and age), `cdi: CdiRecord | None` (mode `limited`, raw and standardised deltas, value,
provisional flag) or the reason it is unavailable, `quality_category`, `reviewers: []`, and
`summary` (NullSummary: unavailable). `has_changes` and the exit-code rule stay.

- **CDI unavailable**: no `cdi_parameters` yet (no retrain has run). The report shows
  "CDI unavailable: run msentinel retrain", the CDI band is skipped, and the quality category is
  the worst of the two remaining bands **[call]**. The analysis does not fail.
- **Risk**: always available. Active repository model if its schema matches; otherwise the
  bundled baseline, with "retraining needed" in the report when a mismatched model was skipped
  (D-241).

### 6.2 RiskScorer (core, Module 3)

`features(git, base, head, deltas, graphs)` wraps today's `compute_features` (Plan 02, schema
v2), reusing the deltas and graphs already computed so nothing is computed twice (SDD SQ-4).
`score(features, model, risk_bands)` → margin and `pred_contribs` through the booster, Platt
probability, band per D-048/`risk_bands`, top 3 by |contribution| excluding the bias term.
Bands: Low < medium boundary ≤ Medium < high ≤ High < critical ≤ Critical.

### 6.3 CdiCalculator (core, Module 4)

`deltas(git, base, head)` returns ΔComplexity, ΔCoupling, ΔDuplication (Plan 02's
`measure_deltas`) plus ΔArchViolations = number of new violating edges in the change (D-112).
`compute(deltas, parameters)` → z = (raw − mean) / max(sd, floor), clipped to ±3, weighted sum
with the Limited-mode weights. `parameters_from(history)` computes the reference statistics.
`degradation_state(history, window)` applies section 5. Pure functions, no I/O.

### 6.4 QualityClassifier (core, Module 8)

`classify(risk_band, cdi_value | None, cdi_history, new_violations) -> "low" | "medium" | "high"`
per section 5. A decision table in the report's Chapter 5.3 (D-219).

### 6.5 Custom rules (core port + CLI adapter, Module 5)

The SDD fixes the shape (CD-3, CD-5, AD-2, SQ-3): CustomRule with `validate()` (Python `ast`
pre-check, not a security boundary), CustomRulePort `run(rule, input_dir, timeout_seconds) ->
RuleResult` (Completed / TimedOut / Failed), findings for base and head, identity = rule +
subject, a head finding absent from the base becomes a Violation, schema and size checks on the
output. The rule contract is not in the log or the SDD, so **[call]**:

- A custom rule is a Python file listed under `custom_rules` in `ms-config.yaml` (already
  parsed by Plan 01's config). It defines `RULE_ID: str`, optional `SEVERITY` (default
  `rules.default_deny_severity`), and `check(graph: dict) -> list[dict]`.
- `graph` = `{"files": [...], "edges": [[source, target], ...], "layers": {file: layer}}`,
  written as `base.json` and `head.json` into a fresh temp input folder, with the rule copied in.
- A finding = `{"subject": {"kind": "file"|"edge"|"layer"|"modules"|"key", "value": ...},
  "message": str, "file": str|null, "line": int|null}`. `modules` values are sorted lists.
- `validate()`: the file parses, defines a function `check` with one parameter and assigns
  `RULE_ID` as a string literal. Nothing else is judged.
- LocalRuleRunner runs `sys.executable -I -S <runner> <input_dir>` with an empty environment
  apart from `SYSTEMROOT` on Windows (needed by Python to start) **[call]**, cwd = input folder,
  and kills it when the total limit expires (`subprocess.run(timeout=...)`). It works on
  Ubuntu and Windows. The runner script ships inside `ms-cli` and imports only the standard
  library.
- Output limits: at most 1,000 findings per revision and 1 MiB of output; anything else is
  Failed with a reason.
- Violations from custom rules carry the rule's severity and the finding's message; no
  suggested fix.

### 6.6 E005 (core, Module 5)

A `deny` whose source and target are the same layer, direct or transitive, is semantic error
E005 and the rule is dropped. Same-layer dependencies are always allowed (D-094), so such a rule
can only be a mistake **[call: covers `->` too, which today silently does nothing]**.

### 6.7 Recording history during training (core, Modules 3, 4, 5)

TrainModel's replay (Plan 02) already walks every integration commit with the live feature
code. For each unit with no merge record (`find_merge`), it now also records (SDD SQ-12, D-264):

- the merge record (commit, first parent, merged_at);
- the violation-edge ledger: new violations at the commit vs its parent under the rules of the
  default branch's config at the parent, recorded as introduced; the same check with base and
  head swapped gives resolved edges **[call: config at the parent, as FR12.15 does for live
  changes]**;
- raw deltas.

After the replay: `cdi_parameters` from the oldest 200 recorded merges; Limited-mode `merge_cdi`
for every merge; `degradation_state` per merge; erosion states per layer pair and window. This is
one core routine, `RecordMerge`'s recording step, called by TrainModel for history.
`RecordMerge.execute(tip)` exists for the hosted pipeline (Plan 04) and reuses the same step.

Violations need graphs at each commit, which the replay already builds, so the extra cost is
policy evaluation per merge. This is measured on httpx against PER-9.

### 6.8 Storage (core port + CLI adapter, Module 9)

`ResultStorePort` gains the SDD operations. `SqliteResultStore` (ms-cli) implements it on the
Table 3.31 schema, with `meta.schema_version` checked on open (a newer file → exit 2 with a
message; an older one → migrated or refused **[call: refuse with "delete .git/mergesentinel/
results.db and retrain"; no migrations before the demo]**).

`ModelStorePort` keeps its operations. ModelFileStore keeps writing and reading the model files;
the active version and model statuses move to `risk_models` (D-267). **[call]** ModelFileStore
takes a small registry with `active_version()`, `set_active(version)`, `record(model, status,
reason)`, implemented by SqliteResultStore in the CLI and by the PostgreSQL adapter in Plan 04.
The `ACTIVE` file is no longer written or read. `risk_models` also stores importance and the
calibration curve. ModelTrainer gains the curve (10 equal-width bins on validation, numpy only)
**[call]**, because the SDD column exists and the work is small.

### 6.9 CLI (Module 9)

- `msentinel analyze`: as now (shallow → 2, `--base`, uncommitted warning, nothing to
  analyse → 0), then prints the report in the SDD Figure 2.8.1.2 layout: base and model line,
  risk with top 3, Change Impact Score, new violations by severity, CDI delta (Limited Debt Mode,
  provisional) or why unavailable, PR Quality Category, and the exit status. Reviewers are
  omitted (not printed as empty). Stores the report in `reports`. Exit 1 on new violations.
- `msentinel retrain`: shallow → 2; runs TrainModel with trigger `cli` and a never-cancelling
  check; stores the training run; prints model type, labelled positives against the minimum
  (30 training / 10 validation), calibration status (and reason), model age, and the merges
  recorded. Exit 0 on success (including "baseline kept: too few positives", section 10), 2 on
  failure.
- `--model-dir` on both commands.

## 7. Left to the builder

Class and module layout inside the named services, SQL details within the SDD tables, exact
output wording within the SDD figure's layout, test fixtures, and the order of tasks.

## 8. Risks

- Time: four days for Plans 03–05 and the SDS upload on 12-13. If Plan 03 overruns, cut in
  this order **[Uzair: confirmed]**: erosion states → degradation states → custom rules.
  Each cut is reported "not done", never shown as working.
- The retrain replay now evaluates policies per merge; PER-9 is re-measured on httpx.
- `feature_schema_version` is text (`"v2"`) in the code and the CLI database; Chapter 3's
  Tables 3.18 and 3.28 change from integer to text (section 10).

## 9. Answers after the builder check (2026-12-10)

**From the log and the SDD**
- **Which merges are recorded:** every first-parent integration unit, bots and units that touch
  no analysed file included (D-248: "every first-parent commit … including direct pushes, rebase
  merges and unanalysed merges"). A unit with no analysed change gets zero raw deltas.
  Bot units therefore also go through `measure_deltas` (cheap: they rarely touch analysed
  files). They remain excluded from training rows, as in Plan 02.
- **Violating edges** (ledger, ΔArchViolations, erosion): violations that are dependency edges
  between two files, or a file and a denied package. These are APL direct and transitive deny
  and closed-layer violations, with `rule_id`, `source_file`, `target_file`, and layers when
  known (SDD Table 3.25; D-112 "new violating edges"; D-096 key `(rule_id, source_file,
  target_file)`). Built-in cycle and coupling violations and custom-rule findings are not edges.
  They are reported in live reports but are not counted in ΔArchViolations, the ledger or
  erosion, in history or live, so live CDIs stay comparable with history. Custom rules
  therefore never run during the replay. Erosion pairs need both layers, so package-target
  edges are in the ledger but in no pair.
- **Velocity** (FR13.3) is the window's flow: violating edges introduced minus resolved per
  layer pair, which is `erosion_states.flow`. Stock is the open edges at the end of the window.
- **CLI tables** (SDD 3.5.6, Table 3.31): the hosted tables' columns (SDD Tables 3.19–3.28)
  with the differences listed there. `reports` = governance_reports' columns plus `id`,
  `branch`, `base_sha`, `head_sha`, `model_version`, `created_at`, and no `comment_id`.
  merge_records has no `pull_request_id` or `coverage`. merge_cdi is Limited only. There are no
  organization or repository columns. training_runs.trigger_type = `cli`. risk_models paths are
  under `.git/mergesentinel/models/`. `meta(schema_version)`. Partial unique indexes: one
  `risk_models` row with status `active`, one `training_runs` row with status `running`, and
  one open `violation_edges` row per `(rule_id, source_file, target_file)` where
  `resolved_merge_id` is null.
- **Report layout** (SRS Figure 2.8.1.2): `Base: <branch> (merge base <sha7>)  Model: <kind>,
  <age> old`; optional warning line; `Risk: <p> (<Band>)` then three indented
  `<feature> = <value>  <±contribution>` lines; `Change Impact Score: <x>`; `New violations:
  <n>` then `<SEVERITY>  <file>:<line>  <rule>` lines; `CDI delta: <x> (Limited Debt Mode)`;
  `PR Quality Category: <High|Medium|Low>`; `Exit status: <n> (<reason>)`. The reviewers line
  is omitted (deferred). "provisional" is appended to the CDI line (D-199).

**Calls (mine, correctable)**
- **History survives a later failure.** Merge records, ledger rows and deltas are facts about
  commits, written as each unit is replayed and skipped when already present. A run that fails
  afterwards keeps them; the next retrain resumes. "A failed run changes nothing" (FR14.9)
  applies to the model. CDI parameters, CDIs and states are computed after the replay, in one
  transaction.
- **Reference statistics with few merges.** `cdi_parameters` are recomputed at every retrain
  while fewer than 200 merges are recorded, then frozen at the first 200.
- **Minimum history.** Below 30 recorded merges with a CDI, the CDI band is skipped (the quality
  category uses the other two bands, as when the CDI is unavailable), `degradation_state` is
  null ("insufficient history"), and erosion is not classified. A window with no merges is
  Stable.
- **Where the states show.** `msentinel retrain` ends by printing the 30-day degradation state
  and each eroding layer pair. `analyze` prints only the SDD figure's lines. Dashboard trends are
  FR6.x, Plan 05.

## 10. Uzair's answers (2026-12-10)

1. **Too few positives is a Succeeded run.** The repository keeps the baseline, and the labelled
   counts are recorded against the minimum (FR14.6). `training_runs.status = succeeded`,
   `model_type = baseline`. `msentinel retrain` exits 0. This changes Plan 02's behaviour
   (`InsufficientHistory` was a Failed run) and its test.
2. **`feature_schema_version` is text** (`"v2"`). Chapter 3's data dictionary changes, in
   Table 3.18 (analysis_runs) and Table 3.28 (risk_models), from `integer` to `text`. The code
   and the shipped baseline are unchanged.
3. **Cut order confirmed:** erosion states → degradation states → custom rules, each reported
   "not done" if cut.

## 11. Uzair's answers at the final review (2026-12-10)

1. **Reference population (C1/I1): option (a).** Merges whose four CDI deltas are all zero
   (no measured change: docs, CI, files outside the analysed languages) are still recorded
   (D-248), but they are left out of the degradation statistics (median, scaled MAD, the sudden
   check, the 30-merge minimum) and of the quality category's CDI bands. Such a merge gets the
   state of the measured merges' window as of its own time. On httpx, 782 of 1,421 units had no
   measured change; with them included the MAD was 0 and 1,286 merges read as sudden events.
   The CDI standardisation parameters (`cdi_parameters`) are unchanged: still the oldest 200
   recorded merges. **[call: Uzair's choice covered the robust statistics and bands only.]**
2. **Gradual band: ±2 scaled MAD** (was ±1).
3. **Minors fixed before the demo:** M1 (rule subprocesses killed with their process group),
   M2 (`RULE_ID: str = ...` accepted), M3 (neutral "retraining needed" reason), M4 (dated
   degradation line), M6 (unreadable results database gives delete-and-retrain advice).
4. **Mockup M4 vs the quality rule:** the approved worst-band rule stands; the Chapter 1–2
   mockup is to be corrected.
5. **Sudden Degradation Event is per merge** (2.5 kept). With option (a) alone, httpx still
   read 63% of measured merges as sudden: its CDIs are heavy-tailed (16% beyond 2.5 scaled MAD)
   and the window rule flagged a whole month after each large merge. Measured on httpx's stored
   history: window rule 63% / 56% / 51% at K = 2.5 / 3.0 / 3.5; per-merge rule 10% / 8% / 6%.
   A merge after a spike now reads from the window mean (usually Gradually Degrading).
