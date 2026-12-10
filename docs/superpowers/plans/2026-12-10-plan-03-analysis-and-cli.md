# Plan 03: Full Analysis in the Core and the CLI — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One `AnalyzeChange` that returns the full governance report (risk, CDI, PR Quality
Category, custom-rule results), merge history recorded by `retrain`, and the CLI's SQLite
storage, `analyze` report and `retrain` command.

**Architecture:** The pure domain services (RiskScorer, CdiCalculator, QualityClassifier,
custom-rule result handling, degradation and erosion classification) live in ms-core. The
history recorder hooks into Plan 02's training replay (D-263). `ResultStorePort` and a small
`ModelRegistry` are new core ports, implemented by `SqliteResultStore` in ms-cli (SDD 3.5.6,
D-267). `LocalRuleRunner` (ms-cli) implements `CustomRulePort`.

**Tech Stack:** Python 3.14; stdlib `sqlite3`, `subprocess`, `ast`; numpy 2.5.5; xgboost-cpu
3.4.1; pytest 9.2.0; ruff 0.17.6.

**Spec:** `docs/superpowers/specs/2026-12-10-plan-03-analysis-and-cli-design.md` (approved
2026-12-10). Background: SDD `Chapter3_MergeSentinel.docx` (CD-2 to CD-5, AD-2, AD-7, AD-10,
SQ-3, SQ-8, SQ-12, 3.5.6).

## Global Constraints

- ms-core and ms-cli: no network-capable imports (D-081, FR16.9). The static guard and the
  audit-hook guard stay green. No pandas, pickle, MLflow or `shap`.
- jscpd only as `jscpd --reporters json --output <tmp> --silent --no-tips <dir>`, with `cwd` set
  to its temp folder. Git is read-only, with `GIT_NO_LAZY_FETCH=1` and `GIT_OPTIONAL_LOCKS=0`.
- CLI storage: `.git/mergesentinel/results.db` and `.git/mergesentinel/models/`, located with
  `git rev-parse --git-common-dir`. `--model-dir <path>` puts both under `<path>` (D-197).
- SQLite: text ids (uuid4 hex), JSON as text, ISO-8601 UTC times, `PRAGMA foreign_keys = ON` on
  every connection. `meta.schema_version = "1"`. Any other value means exit 2 with the message
  `results database schema <found> is not supported; delete <path> and run msentinel retrain`.
- `feature_schema_version` is text (`"v2"`) everywhere (spec §10).
- Limited-mode weights `{"complexity": 0.25, "coupling": 0.3125, "duplication": 0.1875,
  "violations": 0.25}`. SD floors `{"complexity": 1.0, "coupling": 1.0, "duplication": 0.001,
  "violations": 1.0}`. z clipped to ±3. Reference = the oldest 200 recorded merges. Minimum
  history = 30 merges with a CDI. CDIs are always labelled provisional (D-199).
- Risk bands from `Config.risk_bands` (medium, high, critical) = (0.30, 0.60, 0.85) by default:
  p < medium → low, < high → medium, < critical → high, else critical.
- Exit codes: 0 success / no new violations, 1 new violations (`analyze`), 2 error (D-184).
  argparse only.
- Edge violations = rule ids starting `deny:`, `closed:` or `package:`. `builtin:` and `custom:`
  ids are not edges (spec §9).
- Commits as Uzair Sabir Khan with the session trailers, on branch `feat/plan-03-analysis-cli`.
  Never merge without Uzair's go-ahead.
- Cut order if time runs out: Task 12 (erosion) → Task 11 (degradation) → Task 10 (custom
  rules), each reported "not done".

## Review Focus

1. `analyze` before any `retrain` (no `results.db`): the report has baseline risk and "CDI
   unavailable: run msentinel retrain"; the exit code depends on violations only.
2. A `results.db` with another schema version: exit 2 with the delete-and-retrain message; no
   traceback.
3. `retrain` run twice: no duplicate merge records or ledger rows; parameters are recomputed
   only while fewer than 200 merges are recorded.
4. A custom rule that hangs, prints garbage or writes more than 1 MiB: TimedOut or Failed is
   reported, and the analysis finishes.
5. An active model in SQLite whose schema is not `"v2"`: the baseline scores, and the report says
   "retraining needed".

---

### Task 1: E005, a layer that denies itself (ms-core; network imports forbidden)

**Files:** Modify `backend/ms-core/src/ms_core/domain/policy/policy_set.py`. Test
`backend/ms-core/tests/domain/policy/test_policy_set.py`.

**Interfaces:** Produces the `PolicyIssue("E005", line, message, file)` code.

- [ ] **Step 1:** `test_self_deny_is_e005` — parametrised over `deny a ->> a` and `deny a -> a`
  (with `layer a = "src/a/**"`): `check()` returns exactly one issue with code `"E005"` on that
  line, and message `"layer 'a' cannot deny itself: dependencies inside a layer are always
  allowed"`. The rule is dropped: evaluating a same-layer edge gives no violation.
- [ ] **Step 2:** Run → FAIL (no E005).
- [ ] **Step 3:** Report E005 in the semantic checks and drop the rule. Update the code-list
  docstring.
- [ ] **Step 4:** `make test` → PASS.
- [ ] **Step 5:** Commit `feat(policy): E005 for a deny from a layer to itself`.

### Task 2: Training outcomes and the calibration curve (ms-core; network imports forbidden; FR14.6, FR14.8, D-181)

**Files:** Modify `usecases/train_model.py` and `domain/risk/trainer.py`. Tests
`tests/usecases/test_train_model.py` and `tests/domain/risk/test_trainer.py`.

**Interfaces:**
- Produces `TrainingRun.model_type in {"repository-specific", "baseline"}`. Too few positives →
  `status="succeeded"`, `model_type="baseline"`, `reason="baseline kept: <n> training / <m>
  validation positives (minimum 30 / 10)"`, `positives=<training positives>`.
- Produces `ModelTrainer.calibration_curve(booster, validation_rows, calibration) ->
  list[dict]`: 10 equal-width bins of calibrated probability, each `{"lower", "upper", "n",
  "predicted", "observed"}`; empty bins are omitted. Stored in the model manifest under
  `"calibration_curve"`.

- [ ] **Step 1:** Change the existing insufficient-history test to
  `test_too_few_positives_keeps_baseline_and_succeeds`: status `succeeded`, model type
  `baseline`, reason as above, and no model saved. Add `test_calibration_curve_bins`: synthetic
  probabilities in known bins give the expected `n`, `predicted` (mean probability) and
  `observed` (mean label), and the bins come back in ascending order.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement both. The baseline rebuild is not affected: the curve goes into
  repository models' manifests only, and `scripts/build_baseline.py` does not call it.
- [ ] **Step 4:** `make test` → PASS, `test_bundled_baseline` included.
- [ ] **Step 5:** Commit `feat(risk): too few positives keeps the baseline; calibration curve`.

### Task 3: CdiCalculator, the pure parts (ms-core; network imports forbidden; D-050, D-112, D-199)

**Files:** Create `domain/debt/cdi.py`. Test `tests/domain/debt/test_cdi.py`.

**Interfaces (produces):**
- `CdiDeltas(complexity: float, coupling: float, duplication: float, violations: float)`, frozen,
  with `as_dict()`.
- `CdiParameters(means: dict[str, float], std_devs: dict[str, float], weights: dict[str, float],
  provisional: bool, reference_merges: int)`.
- `CdiRecord(mode: str, raw: CdiDeltas, standardised: dict[str, float], value: float,
  provisional: bool)`.
- Constants `LIMITED_WEIGHTS`, `SD_FLOORS`, `REFERENCE_MERGES = 200`, `MIN_HISTORY = 30`,
  `Z_CLIP = 3.0`.
- `is_edge_violation(v: Violation) -> bool`.
- `class CdiCalculator` with:
  - `deltas(raw: RawDeltas, new_violations: list[Violation]) -> CdiDeltas` (violations = the
    count of new edge violations);
  - `parameters_from(history: list[CdiDeltas]) -> CdiParameters` (oldest first; uses the first
    200; SD is the population SD, floored);
  - `compute(deltas: CdiDeltas, p: CdiParameters) -> CdiRecord` (mode `"limited"`).

- [ ] **Step 1:** Tests:
  - `test_deltas_count_edge_violations_only`: `deny:`, `closed:` and `package:` count;
    `builtin:cycle` and `custom:x` do not.
  - `test_parameters_use_oldest_200_and_floors`: 250 deltas where only the first 200 have
    complexity 2 → mean 2; a constant duplication → SD 0.001.
  - `test_compute_clips_and_weights`: a component 10 SDs above its mean gives z = 3.0; the value
    equals Σ weight·z with `LIMITED_WEIGHTS`; `provisional is True`.
  - `test_weights_sum_to_one`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Tests pass. **Step 5:** Commit
  `feat(debt): CDI deltas, standardisation and Limited-mode value`.

### Task 4: RiskScorer (ms-core; network imports forbidden; D-085, D-117, D-127, D-241)

**Files:** Create `domain/risk/scorer.py`. Modify `domain/risk/dataset.py` (live path reuses
precomputed graphs). Test `tests/domain/risk/test_scorer.py`.

**Interfaces (produces):**
- `RiskAssessment(probability: float, band: str, contributions: tuple[tuple[str, float, float],
  ...], model_version: str, schema_version: str, model_kind: str, trained_at: str | None,
  retraining_needed: bool)`. `model_kind` is `"baseline"` or `"repository-specific"`.
  `trained_at` comes from the manifest.
- `risk_band(p: float, bands: tuple[float, float, float]) -> str`.
- `class RiskScorer` with:
  - `features(git, base, head, base_graph, head_graph, changed, author_email=None) ->
    tuple[FeatureVector, RawDeltas]` (same code path as `live_features`, so graphs and jscpd are
    not recomputed);
  - `score(features, model: RiskModel, bands, model_kind: str, retraining_needed: bool) ->
    RiskAssessment` (top 3 by |contribution|, bias excluded, ties broken by feature name).

- [ ] **Step 1:** Tests:
  - `test_risk_band_boundaries`: 0.2999 → low, 0.30 → medium, 0.60 → high, 0.85 → critical.
  - `test_score_with_bundled_baseline`: the probability equals `calibration.probability(margin)`
    and lies in (0, 1); three contributions, sorted by |c|; their values are the feature values.
  - `test_features_match_live_features`: `RiskScorer.features` equals `live_features` on the
    same pair (parity, D-240).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `make test` → PASS (the existing
  parity test is still green). **Step 5:** Commit `feat(risk): RiskScorer with bands and top-3
  contributions`.

### Task 5: QualityClassifier (ms-core; network imports forbidden; D-121, FR12.17)

**Files:** Create `domain/quality.py`. Test `tests/domain/test_quality.py`.

**Interfaces:** Produces `classify(risk_band: str, cdi_value: float | None, cdi_history:
list[float], new_violations: list[Violation]) -> str` returning `"high"`, `"medium"` or `"low"`.
The CDI band is used only when `cdi_value` is not None and `len(cdi_history) >= MIN_HISTORY`:
≤ median → good, ≤ 90th percentile (numpy, linear) → fair, else poor.

- [ ] **Step 1:** A parametrised `test_quality_category_decision_table` covering:
  - each risk band;
  - CDI at the median, at the 90th percentile and above it;
  - violations: none, medium only, one critical;
  - CDI None, and a history of 29 → the CDI band is skipped;
  - the worst band wins.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Pass. **Step 5:** Commit
  `feat(quality): PR Quality Category as the worst of three bands`.

### Task 6: Storage ports and SqliteResultStore; the active model in SQLite (ms-core ports + ms-cli; network imports forbidden; D-197, D-266, D-267)

**Files:**
- Create `ms-core/src/ms_core/ports/results.py`.
- Modify `ports/models.py` and `adapters/model_files.py`.
- Create `ms-core/src/ms_core/adapters/memory_registry.py`.
- Create `ms-cli/src/ms_cli/storage.py`.
- Tests: `ms-cli/tests/test_storage.py`, `ms-core/tests/adapters/test_model_files.py`.

**Interfaces (produces):**
- `ports/results.py`:
  - `MergeRecord(sha: str, parent: str, merged_at: datetime, deltas: CdiDeltas,
    degradation_state: str | None = None)`.
  - `ViolationEdge(rule_id, source_file, target_file, source_layer: str | None, target_layer:
    str | None, severity, introduced: str, resolved: str | None)`.
  - `ResultStorePort` (Protocol) with:
    - `last_recorded_commit() -> str | None`, `find_merge(sha) -> MergeRecord | None`;
    - `save_merge(record: MergeRecord, introduced: list[ViolationEdge], resolved:
      list[tuple[str, str, str]]) -> None` (resolves the open edge with that identity);
    - `history() -> list[MergeRecord]` (oldest first);
    - `edges() -> list[ViolationEdge]`;
    - `current_cdi_parameters() -> tuple[str, CdiParameters] | None`,
      `save_cdi_parameters(p) -> str`;
    - `save_merge_cdi(sha, record: CdiRecord, parameters_id: str) -> None` (replaces);
    - `cdi_history() -> list[tuple[str, datetime, float]]`;
    - `set_degradation_state(sha, state: str | None) -> None`;
    - `save_erosion_states(states: list[ErosionState]) -> None` (replaces all);
    - `save_training_run(run: TrainingRun, manifest: dict | None) -> None`;
    - `save_report(report, branch: str) -> str`.
    - `ErosionState` is declared here as a dataclass with fields `(source_layer, target_layer,
      window, flow, stock, state, as_of)`; Task 12 fills it.
- `ports/models.py`:
  - `ModelRegistry` (Protocol): `active_version() -> str | None`, `record_model(model, status:
    str, reason: str | None, model_path: str, calibration_path: str | None) -> None`,
    `set_active(version: str) -> None` (the old active becomes `retired`; one transaction).
  - `ModelStorePort` gains `active_version() -> str | None`.
- `ModelFileStore(root: Path, registry: ModelRegistry)`. It no longer reads or writes `ACTIVE`.
  `save()` records `"training"` → `"uncalibrated"` or stays saved; `activate()` calls
  `set_active`. `load_active()` returns None when there is no active version, the version is
  missing, or the schema differs. `InMemoryModelRegistry` (core) serves tests and Plan 04 until
  PostgreSQL.
- `ms_cli/storage.py`:
  - `SqliteResultStore(path: Path)` implements `ResultStorePort` and `ModelRegistry` on the SDD
    Table 3.31 schema (spec §9), with the three partial unique indexes and `meta`.
  - `open_storage(git_common_dir: Path, model_dir: Path | None) -> tuple[SqliteResultStore,
    ModelFileStore]`.
  - `UnsupportedSchema(Exception)` carries the exit-2 message.

- [ ] **Step 1:** Tests (ms-cli):
  - `test_schema_created_with_meta_and_partial_indexes` (sqlite_master lists them).
  - `test_one_active_model` (a second `set_active` retires the first; at most one active row).
  - `test_save_merge_and_resolve_edge`.
  - `test_unknown_schema_version_refused` (message as in Global Constraints).
  - `test_foreign_keys_on`.
  - `test_default_location_uses_git_common_dir` (a worktree and the main checkout share one
    file).
  - Update `test_model_files.py`: the `ACTIVE`-file tests become registry tests; dangling and
    garbage pointers still give None.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `make test` → PASS.
  **Step 5:** Commit `feat(storage): ResultStorePort, SQLite store, active model in risk_models
  (D-267)`.

### Task 7: Recording history during training (ms-core; network imports forbidden; D-248, D-263, D-264, FR13.1, FR13.2)

**Files:**
- Modify `domain/risk/dataset.py`.
- Create `usecases/record_merge.py`.
- Modify `usecases/train_model.py`.
- Test `tests/usecases/test_record_merge.py`.

**Interfaces:**
- Consumes Tasks 3 and 6.
- Produces:
  - `UnitReplay(unit, base, head, base_graph, head_graph, changed, deltas: RawDeltas)`.
  - `build_dataset(..., on_unit: Callable[[UnitReplay], None] | None = None)`. It is called for
    every unit in order, bots and units without analysed files included. Those get
    `measure_deltas` too, which is zero when no analysed file changed. Rows are unchanged.
  - `HistoryRecorder(git, store: ResultStorePort)` with:
    - `on_unit(replay) -> None`: skip if `find_merge`; policies and config from `load_policies(git,
      replay.base)`; introduced = edge violations of `new_violations(ps, base_g, head_g, cfg)`;
      resolved = edge identities of `new_violations(ps, head_g, base_g, cfg)`; `save_merge`;
    - `finish() -> HistorySummary(merges_recorded: int, total_merges: int)`: parameters are
      recomputed if none exist or `len(history) < 200`, otherwise kept; then every merge's CDI is
      (re)computed with the current parameters.
  - `TrainModel(git, store, window_days, repository_url, results: ResultStorePort | None =
    None)`. With `results`, it records history through `HistoryRecorder` and saves the training
    run. `TrainResult` gains `history: HistorySummary | None`.

- [ ] **Step 1:** Tests on `tests/usecases/fixtures.planted_repository` with a two-layer policy:
  - `test_retrain_records_every_first_parent_unit` (bot units included).
  - `test_ledger_introduces_and_resolves_edges` (a commit adds a denied import and a later one
    removes it).
  - `test_second_retrain_adds_nothing` (Review Focus 3).
  - `test_parameters_frozen_after_200` (with `REFERENCE_MERGES` monkeypatched to 5).
  - `test_history_kept_when_training_fails_after_replay`.
  - `test_history_recorded_when_too_few_positives`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `make test` → PASS, and the
  Plan 02 training tests are unchanged. **Step 5:** Commit `feat(history): retrain records
  merges, deltas, edge ledger and CDI (D-263, D-264)`.

### Task 8: AnalyzeChange returns the governance report (ms-core; network imports forbidden; FR5.2, FR5.4, FR12.17, FR16.1)

**Files:** Modify `usecases/analyze_change.py`. Test `tests/usecases/test_analyze_change.py`.

**Interfaces:**
- Consumes Tasks 3–7.
- Produces:
  - `AnalysisContext` gains `models: ModelStorePort | None = None` and `results:
    ResultStorePort | None = None`. With `models=None` there is no risk section (Plan 01
    behaviour kept for `policy`-only callers).
  - `GovernanceReport(ArchitectureResult)`, extra fields with defaults: `risk: RiskAssessment |
    None`, `cdi: CdiRecord | None`, `cdi_unavailable: str | None`, `quality_category: str |
    None`, `reviewers: tuple = ()`, `summary_status: str = "unavailable"`,
    `custom_rule_results: tuple = ()`.
  - `execute()` returns `GovernanceReport` and saves it via `results.save_report` when results
    is given.
  - Model choice: `load_active()`. If that is None, use `load_baseline()`, with
    `retraining_needed = active_version() is not None` (Review Focus 5).

- [ ] **Step 1:** Tests:
  - `test_report_has_risk_cdi_quality_after_retrain` (fixture retrained with results).
  - `test_report_before_retrain_cdi_unavailable` (message `"CDI unavailable: run msentinel
    retrain"`; quality from two bands; Review Focus 1).
  - `test_schema_mismatch_uses_baseline_and_flags_retraining`.
  - `test_no_changes_report_unchanged` (D-247).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement: CDI deltas from the same `RawDeltas` the
  scorer returns (SDD SQ-4: computed once); risk; quality; save. **Step 4:** `make test` → PASS.
  **Step 5:** Commit `feat(analyze): full governance report from one AnalyzeChange`.

### Task 9: CLI analyze and retrain (ms-cli; network imports forbidden; FR16.1–FR16.8, D-184, D-197)

**Files:**
- Modify `ms_cli/main.py` and `ms_cli/analyze_cmd.py`.
- Create `ms_cli/retrain_cmd.py`.
- Tests `tests/test_analyze_cmd.py`, `tests/test_retrain_cmd.py`.

**Interfaces:** Consumes Tasks 6–8. Produces:
- `msentinel analyze [--base B] [--model-dir P]`;
- `msentinel retrain [--base B] [--model-dir P]` (trains on the default branch's tip; trigger
  `cli`; never cancels);
- `render(report, default_branch) -> str` in the spec §9 layout.

- [ ] **Step 1:** Tests:
  - `test_analyze_prints_report_layout`. Line order: `Base:` … `Model:`, `Risk:`, three
    contribution lines, `Change Impact Score:`, `New violations:`, `CDI delta: … (Limited Debt
    Mode, provisional)` or the unavailable line, `PR Quality Category: High|Medium|Low`, `Exit
    status:`. No reviewers line.
  - `test_analyze_stores_report_row`.
  - `test_retrain_prints_summary_and_exit0`: model type, positives against "30 training / 10
    validation", calibration status, model age, merges recorded.
  - `test_retrain_shallow_exit2`.
  - `test_retrain_too_few_positives_exit0`.
  - `test_model_dir_override`.
  - `test_bad_schema_exit2` (Review Focus 2).
  - Update `test_offline.py`: the `unshare -rn` / audit-hook run covers `retrain` and then
    `analyze`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `make test` → PASS.
  **Step 5:** Commit `feat(cli): analyze report and retrain with SQLite storage`.

### Task 10: Custom rules with a time limit (ms-core + ms-cli; network imports forbidden; FR12.11, D-124, D-216, D-223) — cut third

**Files:**
- Create `ms-core/src/ms_core/domain/policy/custom.py` and `ms-core/src/ms_core/ports/rules.py`.
- Create `ms-cli/src/ms_cli/rule_runner.py` and `ms-cli/src/ms_cli/_rule_main.py`.
- Modify `usecases/analyze_change.py`.
- Tests `ms-core/tests/domain/policy/test_custom.py`, `ms-cli/tests/test_rule_runner.py`.

**Interfaces:**
- Produces in core:
  - `CustomRule(path: str, source: str, timeout_s: int)` with `validate() -> str | None`.
  - `Finding(kind, value, message, file, line)`.
  - `RuleResult(status: "completed" | "timed_out" | "failed", base: tuple[Finding, ...], head:
    tuple[Finding, ...], error: str | None)`.
  - `parse_output(data: bytes) -> RuleResult`, enforcing at most 1,000 findings per revision,
    1 MiB, and the spec §6.5 schema.
  - `new_violations(rule_id, severity, result) -> list[Violation]`, with rule id
    `custom:<RULE_ID>`, identity (rule, kind, value), and no suggested fix.
  - `graph_document(graph, layers) -> dict`.
  - `CustomRulePort.run(rule, input_dir: Path, timeout_s: int) -> RuleResult`.
- Produces in ms-cli: `LocalRuleRunner`, which runs `sys.executable -I -S _rule_main.py
  <input_dir>` with `env={}` (plus `SYSTEMROOT` on Windows), `cwd=input_dir` and
  `timeout=timeout_s`.
- `AnalyzeChange` reads each `config.custom_rules` file at the merge base, validates it, writes
  `base.json` and `head.json`, runs it through the port when `AnalysisContext.rule_runner` is
  set, and adds the results to `custom_rule_results` and the new violations.

- [ ] **Step 1:** Tests:
  - `test_validate_requires_rule_id_and_check`.
  - `test_parse_output_limits` (1,001 findings → failed; > 1 MiB → failed; bad JSON → failed).
  - `test_new_findings_by_subject_not_line`.
  - `test_runner_times_out` (a `while True: pass` rule with timeout 1 → `timed_out` within 5 s).
  - `test_runner_completed`.
  - `test_runner_garbage_output_failed`.
  - `test_analyze_reports_timed_out_rule_and_continues` (Review Focus 4).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `make test` → PASS.
  **Step 5:** Commit `feat(rules): custom rules through CustomRulePort with a local runner`.

### Task 11: Degradation state (ms-core + ms-cli; network imports forbidden; D-053, D-114, FR13.4) — cut second

**Files:** Modify `domain/debt/cdi.py` and `usecases/record_merge.py`, and `ms_cli/retrain_cmd.py`
(print). Test `tests/domain/debt/test_degradation.py`.

**Interfaces:**
- Produces `WINDOWS = ("7d", "30d", "90d", "last50")` and
  `CdiCalculator.degradation_state(history: list[tuple[datetime, float]], window: str, as_of:
  datetime) -> str | None`, returning `"improving"`, `"stable"`, `"gradually_degrading"`,
  `"sudden_degradation_event"` or None. The rule:
  - None if fewer than 30 merges up to `as_of`.
  - Window empty → stable.
  - Any window CDI > median(all ≤ as_of) + 2.5·1.4826·MAD → sudden_degradation_event.
  - Otherwise compare the window mean m_w with the window means at every earlier merge
    position: their median M and scaled MAD S. If m_w > M + S → gradually_degrading; if
    m_w < M − S → improving; else stable (with S = 0, a strict > / < against M).
- `HistoryRecorder.finish()` sets each merge's state for the 30-day window, as of that merge.
  `retrain` prints `Degradation (30 days): <State>`.

- [ ] **Step 1:** Tests:
  - `test_insufficient_history_none`.
  - `test_empty_window_stable`.
  - `test_spike_is_sudden_event`.
  - `test_rising_mean_gradual`.
  - `test_falling_mean_improving`.
  - `test_last50_window`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement with prefix sums, so it is O(n) per window.
  **Step 4:** `make test` → PASS. **Step 5:** Commit `feat(debt): degradation states over
  rolling windows`.

### Task 12: Erosion per layer pair (ms-core + ms-cli; network imports forbidden; D-096, D-264, FR13.3) — cut first

**Files:**
- Modify `domain/policy/evaluator.py`, `domain/config.py` (`erosion.eroding_above`,
  `erosion.recovering_below`, ints, defaults 0 and 0), `usecases/record_merge.py` and
  `ms_cli/retrain_cmd.py`.
- Test `tests/domain/policy/test_erosion.py`.

**Interfaces:**
- Produces `PolicyEvaluator.erosion(edges: list[ViolationEdge], merges: list[MergeRecord],
  window: str, as_of: datetime, config: Config) -> list[ErosionState]`. Only pairs where both
  layers are known. flow = introduced − resolved in the window (velocity, FR13.3); stock = open
  at the window's end. flow > eroding_above → `eroding`; flow < recovering_below →
  `recovering`; else `stable`. Empty if fewer than 30 merges.
- `finish()` saves the states for all four windows as of the last merge. `retrain` prints each
  eroding pair (30 days) as `Eroding: <src> -> <dst> (+<flow> edges, <stock> open)`, or
  `Erosion (30 days): no eroding layer pairs`.

- [ ] **Step 1:** Tests:
  - `test_flow_and_stock`.
  - `test_package_edges_excluded_from_pairs`.
  - `test_thresholds_from_config`.
  - `test_insufficient_history_empty`.
  - A config test for the new keys, with unknown keys reported as before.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `make test` → PASS.
  **Step 5:** Commit `feat(policy): erosion per layer pair from the edge ledger`.

### Task 13: Measured run on httpx (data run; PER-9, PER-10, FR16.9)

- [ ] **Step 1:** Clone `/home/claude/data/httpx.git` locally into `/tmp/httpx-demo`, a full,
  non-bare clone with `origin/HEAD` set. Create a branch with one real-looking change.
- [ ] **Step 2:** Under `unshare -rn` (no network), time `msentinel retrain` and `msentinel
  analyze`. Expected: retrain ≤ 20 min (PER-9), analyze ≤ 5 min (PER-10), both exit with their
  documented codes.
- [ ] **Step 3:** Save the outputs and timings to `docs/superpowers/ledgers/plan-03-httpx-run.md`
  (generated text, not hand-typed). Commit `docs: Plan 03 measured run on httpx`.
