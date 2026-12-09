# Plan 02: Risk-Model Training and the Bundled Baseline — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (Native execution, chosen by Uzair). Every task is spec-driven and test-driven (Uzair, 2026-12-09): write the failing test first, watch it fail, then implement. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A tested training pipeline in `ms-core` that turns git history into a calibrated XGBoost risk model, a bundled baseline trained on flask, requests, express and axios, the httpx pilot, and the core D-115 evaluation for Chapter 4.2.

**Architecture:** One code path (design approach A). Domain code under `ms_core/domain/{history,debt,risk}`, a `ModelStorePort` with a file adapter, and the `TrainModel` use case. `scripts/build_baseline.py` and `evaluation/*.py` are thin callers; only `evaluation/` may use pandas.

**Tech Stack:** Python 3.14, git (read-only), xgboost-cpu 3.4.1, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.9.1, imbalanced-learn 0.14.2, lizard 1.26.1, jscpd 5.4.3 (native binary from its wheel); evaluation only: pandas 3.1.2, matplotlib 3.11.2. pytest 9.2.0, ruff 0.17.6.

**Spec:** `docs/superpowers/specs/2026-12-08-plan-02-risk-training-design.md` (approved 2026-12-09), extending `docs/specs/01-core-and-cli.md` §8–§9.

## Global Constraints

- Packages: `backend/ms-core` and `backend/ms-cli` (network imports forbidden; the static and audit-hook guards must stay green); `scripts/` and `evaluation/` (repository tools; network allowed only for cloning; pandas allowed).
- Owner of every task: Uzair (Modules 3, 4; Module 9 FE-4).
- No pickle; models are XGBoost JSON, calibration and manifest JSON (D-083, D-197). No MLflow, DVC, orchestrators, `shap` (skills guide B4, C2).
- jscpd is run only as `jscpd --reporters json --output <tmp> --silent --no-tips <dir>`, never with `--semantic*` or any URL option (jscpd 5.4 can download models and call embedding APIs).
- Feature schema `"v1"`: `lines_added, lines_deleted, files_touched, delta_complexity, delta_coupling, delta_duplication, change_impact, new_edges, author_prior_changes, author_recent_changes, file_prior_changes, file_distinct_authors, file_age_days`, in that order (Spec 01 §9.1).
- Every time-based value is measured from the base commit's **committer** date (D-240); authors through `.mailmap` per D-243.
- Supported files only: `.py .js .jsx .ts .tsx` (D-165).
- Labelling: keywords `fix, bug, patch, hotfix, defect, error, crash` or `fixes #N`; exclusions `refactor, style, format, lint, cleanup, rename, docs, chore`; not a fix if the line starts with `Revert`; introducer drop below 3 non-blank changed lines; revert window 14 days; W = 365 days unless the pilot decision changes it (D-042, D-043, D-099–D-101; design §3, §5.4).
- Training settings (design §5.7): `binary:logistic`, `logloss`, `gbtree`, `hist`, `max_depth=4`, `eta=0.05`, `min_child_weight=5`, `subsample=0.8`, `colsample_bytree=0.8`, `lambda=1.0`, up to 1000 rounds, early stopping 50, no `scale_pos_weight`, `seed=42`, `nthread=1`; SMOTE `k_neighbors=min(5, positives−1)`, `random_state=42`; minimums 30 training / 10 validation positives.
- After early stopping the booster is truncated to `best_iteration + 1` trees before saving, so every later prediction uses exactly the saved trees.
- JSON files are written with `sort_keys=True`, `indent=2`, UTF-8, `\n` line endings, so rebuilds are byte-identical; timings go to `run.json` only.
- Test names carry no ATC IDs yet (Part F #5 deferred by Uzair).

## Review Focus

1. A touched file that is binary or not valid UTF-8 → its complexity and duplication contribute 0; the unit still gets features (Task 6: `test_non_utf8_file_contributes_zero`).
2. A blamed line whose commit belongs to no first-parent unit (history root, unmerged branch, grafts) → counted as unmapped, never a crash (Task 4: `test_unmapped_blame_counted`).
3. jscpd missing, failing or exceeding 60 s → ΔDuplication 0 and the failure counted (Task 6: `test_jscpd_failure_gives_zero_and_counts`).
4. An octopus merge (3+ parents) on first-parent history → one merge unit, author of the second parent (Task 2: `test_octopus_merge_is_one_unit`).
5. A history with zero labelled units or no positives → `TrainingRun` fails with "insufficient history" and the counts, the current model stays (Task 13: `test_empty_history_insufficient`).

---

### Task 1: Dependencies and git port extensions

Package: ms-core (no network) · Implements: D-083, D-116, D-117, D-197, design §5.3–§5.4

**Files:** Modify `backend/ms-core/pyproject.toml`, `src/ms_core/ports/git.py`, `src/ms_core/adapters/git_cli.py`; Test `tests/adapters/test_git_cli.py`, `tests/test_no_network_imports.py` (unchanged, must pass)

**Interfaces:**
- Produces: `CommitInfo` gains `committed_at: datetime`; `GitRepositoryPort.commits_in_range(exclude: str, include: str) -> list[CommitInfo]` (oldest first, all commits reachable from `include` and not from `exclude`); `unified_diff(base: str, head: str, paths: list[str]) -> str` (`git diff -U0 --no-color -M base head -- paths`, decoded with surrogateescape); `blame_lines(rev: str, path: str, lines: list[int]) -> dict[int, str]` (line number at `rev` → commit SHA, using `git blame -w -M -C --porcelain` with one `-L n,n` per contiguous range).

- [ ] **Step 1: Failing tests** — `test_commit_info_has_committer_date` (author and committer dates differ in the fixture; both read back); `test_commits_in_range_of_merge` (`commits_in_range(merge^1, merge^2)` returns exactly the side-branch commits, oldest first); `test_unified_diff_hunks` (deleted line 2 of a 3-line file appears as `@@ -2 +1,0 @@`-style hunk text); `test_blame_lines_maps_to_introducing_commits` (two commits each add one line; blame of lines 1 and 2 returns those SHAs); `test_blame_ignores_whitespace_only_change` (a later re-indent does not take the blame, `-w`).
- [ ] **Step 2: Run** `.venv/bin/python -m pytest backend/ms-core/tests/adapters -q` → the five new tests FAIL (missing attributes/methods).
- [ ] **Step 3: Implement** the three methods and `committed_at` (`%cI` field). Add to `dependencies`: `xgboost-cpu==3.4.1`, `numpy==2.5.5`, `scipy==1.18.1`, `scikit-learn==1.9.1`, `imbalanced-learn==0.14.2`, `lizard==1.26.1`, `jscpd==5.4.3`; reinstall the venv.
- [ ] **Step 4: Run** `make test` → all pass, including `test_core_imports_no_network_modules` and `test_commands_open_no_socket` (imports of the new libraries open no socket).
- [ ] **Step 5: Commit** `feat(core): git port for training (ranges, diffs, blame) and ML dependencies`

### Task 2: Integration units and authors

Package: ms-core (no network) · Implements: D-082, D-243, D-109 (bot filter), design §5.4

**Files:** Create `src/ms_core/domain/history/__init__.py`, `src/ms_core/domain/history/units.py`; Test `tests/domain/history/test_units.py`

**Interfaces:**
- Consumes: `GitRepositoryPort.first_parent_commits`, `commits_in_range` (Task 1).
- Produces: `IntegrationUnit(sha: str, base: str | None, kind: Literal["merge", "squash", "single"], commits: tuple[str, ...], author_name: str, author_email: str, merged_at: datetime, message_line: str, full_messages: tuple[str, ...])` (frozen); `integration_units(git, tip: str) -> list[IntegrationUnit]` oldest first; `is_bot(name: str, email: str) -> bool`; `unit_index(units) -> dict[str, str]` (every commit SHA → owning unit SHA).
- Rules: a first-parent commit with ≥ 2 parents is a `merge` unit owning itself plus `commits_in_range(parents[0], parents[1])`, authored by the second parent's author; its `message_line` is the first non-empty body line when the subject starts with `Merge pull request`, else the subject. A single-parent commit is `squash` if its subject ends with `(#<digits>)`, else `single`; it owns itself; author = its author; `message_line` = subject. `merged_at` = the first-parent commit's committer date; `base` = its first parent (None for the root). `is_bot`: name contains `[bot]`, or name/email contains `dependabot` or `renovate` (case-insensitive).

- [ ] **Step 1: Failing tests** — `test_squash_unit` (subject `Fix parser (#12)` → kind squash, message_line `Fix parser (#12)`); `test_merge_unit_owns_branch_commits_and_uses_pr_title` (GitHub-style merge `Merge pull request #3 from u/fix-x` with body `Add retries` → message_line `Add retries`, author = branch author, commits = merge + 2 branch commits); `test_single_parent_without_pr_number_is_single`; `test_octopus_merge_is_one_unit`; `test_unit_index_maps_branch_commits`; `test_mailmap_author_identity` (`.mailmap` maps an alias email to the canonical one); `test_is_bot` (`dependabot[bot]`, `renovate-bot`, `Alice` → True, True, False).
- [ ] **Step 2: Run** `pytest backend/ms-core/tests/domain/history -q` → FAIL (module missing).
- [ ] **Step 3: Implement** in `units.py`.
- [ ] **Step 4: Run** → PASS; `make test` green.
- [ ] **Step 5: Commit** `feat(history): integration units and authors (D-082, D-243)`

### Task 3: Bug-fix detection

Package: ms-core (no network) · Implements: D-043, D-101, design §5.4

**Files:** Create `src/ms_core/domain/risk/__init__.py`, `src/ms_core/domain/risk/labelling.py`; Test `tests/domain/risk/test_bugfix.py`

**Interfaces:**
- Produces: `is_bug_fix(message_line: str) -> bool`.
- Rules (whole words, case-insensitive): fix words `fix, fixes, fixed, fixing, bug, bugs, bugfix, bugfixes, patch, patches, patched, hotfix, hotfixes, defect, defects, error, errors, crash, crashes, crashed` or `fixes #<digits>` (D-101; `closes #N` is not a fix marker); not a fix if any exclusion word `refactor, style, format, lint, cleanup, rename, docs, chore` (also as a prefix like `docs:`) is present; not a fix if the line starts with `Revert`.

- [ ] **Step 1: Failing test** — parametrised `test_is_bug_fix` with cases: `Fix crash on empty body` → True; `fixes #42` → True; `Add test fixture` → False (`fixture` is not a fix word); `docs: fix typo` → False; `Refactor error handling` → False; `Revert "Fix parser"` → False; `Prefix handling` → False; `Hotfix: timeouts` → True; `Handle Errors in client` → True.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(risk): bug-fix message detection (D-043, D-101)`

### Task 4: SZZ and revert labelling (ChangeLabeller)

Package: ms-core (no network) · Implements: D-042, D-043, D-099, D-100, CD-4b `ChangeLabeller`, design §5.4

**Files:** Modify `src/ms_core/domain/risk/labelling.py`; Create `src/ms_core/domain/risk/diff.py`; Test `tests/domain/risk/test_labelling.py`

**Interfaces:**
- Consumes: Task 1 port methods; `IntegrationUnit`, `unit_index`, `is_bot` (Task 2); `is_bug_fix` (Task 3).
- Produces (`diff.py`): `Hunk(path: str, old_start: int, old_len: int, new_start: int, new_len: int, removed: tuple[str, ...], added: tuple[str, ...])`; `parse_unified_diff(text: str) -> list[Hunk]`; `nonblank_changed_lines(hunks) -> int`.
- Produces (`labelling.py`): `UnitLabel(unit: str, label: int, confidence: Literal["high", "low", "none"], szz: bool, revert: bool, first_fix_at: datetime | None)`; `LabelStats(fixes: int, blamed_lines: int, unmapped_lines: int, reverts: int, revert_formats: dict[str, int])`; class `ChangeLabeller` with `bug_fixes(units) -> list[IntegrationUnit]`, `szz_introducers(git, fix, index, units_by_sha) -> set[str]`, `revert_introducers(units, index) -> dict[str, datetime]` (reverted unit → revert time), `label(git, units, window_days: int, cancelled: Callable[[], bool]) -> tuple[dict[str, UnitLabel], LabelStats]`.
- Rules: SZZ blames, at `fix.base`, the old-side line numbers of removed lines in supported files of the fix's diff (`unified_diff(fix.base, fix.sha, supported changed paths)`), skipping lines blank in the base; each blamed commit maps through `unit_index` to a unit; unknown commits count as unmapped. An introducer is kept only if it is not the fix itself, it merged before the fix, `fix.merged_at − introducer.merged_at ≤ window_days`, and its own supported-file diff has ≥ 3 non-blank changed lines. Revert: any message in a unit's `full_messages` containing `This reverts commit <sha>` whose SHA maps to a unit merged ≤ 14 days (and ≤ window) before the revert. Label 1 if SZZ or revert fires; confidence `high` if both, `low` if one, `none` for negatives. `cancelled()` is checked after each fix.

- [ ] **Step 1: Failing tests** — fixture builder in `tests/domain/risk/conftest.py` creating a repo with: A (adds 4-line function), B (unrelated), C (`Fix bug in function`, changes A's lines). Tests: `test_parse_unified_diff_hunks`; `test_szz_blames_introducer` (A labelled 1, low, szz); `test_introducer_outside_window_not_labelled` (window 1 day, dates 10 days apart → 0); `test_small_introducer_dropped` (introducer with 2 non-blank lines → 0); `test_revert_within_14_days` (unit reverted after 3 days → 1, revert); `test_revert_after_14_days_ignored`; `test_both_strategies_high_confidence`; `test_unmapped_blame_counted` (fix of a line from a commit outside first-parent history via a grafted root → unmapped_lines ≥ 1, no exception); `test_cancelled_stops_labelling` (cancelled returns True → `label` raises `TrainingCancelled`).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (`TrainingCancelled(Exception)` defined in `labelling.py`). **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(risk): SZZ-inspired and revert-based labelling (D-099, D-100)`

### Task 5: httpx pilot and decision point

Package: evaluation (network for cloning only; pandas allowed) · Implements: design §5.2, V-08, V-10, V-19, V-21, PER-9

**Files:** Create `evaluation/requirements.txt` (`pandas==3.1.2`, `matplotlib==3.11.2`), `evaluation/common.py`, `evaluation/pilot.py`; Outputs `evaluation/outputs/pilot/*.csv`, `pilot.md`

**Interfaces:**
- Consumes: Tasks 1–4. Produces: `clone_for_training(url: str, dest: Path, branch: str) -> Path` in `common.py` (the D-103 command: `git clone --bare --single-branch --branch <branch> --no-tags --filter=blob:limit=10m <url> <dest>`), reused by Tasks 14–15.

- [ ] **Step 1: Write `pilot.py`** computing, for encode/httpx at its default-branch tip (SHA recorded): unit counts by kind and the single-parent share; bug-fix count; a 30-line random sample (seed 42) of fix message lines to `fix_sample.csv` for Uzair's hand check; LabelStats (unmapped fraction, revert formats); introduce-to-fix delays (median, p75, p90 days); labelled units and positives in the production and evaluation splits for W ∈ {90, 180, 365}; wall-clock per stage; V-19 (`git rev-parse --git-common-dir` from a worktree equals the main one).
- [ ] **Step 2: Run** `python evaluation/pilot.py` → `pilot.md` written; record its summary in the ledger.
- [ ] **Step 3: Decision point.** If W = 365 gives ≥ 30/10 positives in the production split and the evaluation split is computable, continue unchanged. Otherwise stop and bring the numbers to Uzair with options; nothing downstream uses a changed W without his answer.
- [ ] **Step 4: Commit** `feat(evaluation): httpx mining pilot`

### Task 6: CDI raw deltas (measurement)

Package: ms-core (no network) · Implements: D-105, D-106, D-112, Spec 01 §8, design §5.3

**Files:** Create `src/ms_core/domain/debt/__init__.py`, `src/ms_core/domain/debt/measure.py`; Test `tests/domain/debt/test_measure.py`

**Interfaces:**
- Consumes: `GitRepositoryPort.read_files`; `DependencyGraph.fan_out` (Plan 01).
- Produces: `RawDeltas(complexity: float, coupling: float, duplication: float, jscpd_failed: bool)`; `file_complexity(path: str, source: bytes) -> int` (Lizard `analyze_source_code(path, text).CCN`, 0 if not UTF-8 or unsupported); `duplication_share(files: dict[str, bytes], timeout_s: float = 60.0) -> float | None` (writes files to a temp dir, runs jscpd per Global Constraints, returns `percentage / 100`, `None` on failure/timeout/missing binary); `measure_deltas(git, base, head, touched: list[str], base_graph, head_graph) -> RawDeltas`. jscpd binary: `Path(sysconfig.get_path("scripts")) / ("jscpd.exe" if Windows else "jscpd")`, falling back to `shutil.which("jscpd")`. Deleted files count as absent at head; added files as absent at base.

- [ ] **Step 1: Failing tests** — `test_file_complexity_python_and_ts` (the Task-verified samples: Python function with if+for → 3; TS arrow `a > 1 ? 2 : 3` → 2); `test_delta_complexity_head_minus_base`; `test_delta_coupling_is_fanout_change`; `test_duplication_share_detects_copy` (two identical 30-line files → > 0); `test_non_utf8_file_contributes_zero`; `test_jscpd_failure_gives_zero_and_counts` (monkeypatched binary path to a missing file → duplication 0.0, jscpd_failed True).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(debt): raw CDI deltas with Lizard and jscpd (D-105, D-112)`

### Task 7: History features

Package: ms-core (no network) · Implements: Spec 01 §9.1, D-240, D-243

**Files:** Create `src/ms_core/domain/history/features.py`; Test `tests/domain/history/test_features.py`

**Interfaces:**
- Consumes: `IntegrationUnit` (Task 2), `GitRepositoryPort.changed_files`.
- Produces: class `HistoryIndex` with `HistoryIndex.build(git, units: list[IntegrationUnit]) -> HistoryIndex` and `features(author_email: str, touched: list[str], as_of: datetime) -> dict[str, float]` returning exactly `author_prior_changes, author_recent_changes, file_prior_changes, file_distinct_authors, file_age_days`. Only units with `merged_at < as_of` count; recent = last 90 days; file means are over touched supported files; a file never changed before → prior 0, authors 0, age 0. Author identity = lower-cased email after `.mailmap`.

- [ ] **Step 1: Failing tests** — `test_author_prior_and_recent_counts`; `test_file_means_over_touched_files`; `test_units_at_or_after_as_of_ignored` (no leakage); `test_new_file_has_zero_history`.
- [ ] **Step 2–4:** Run FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(history): author and file history features (D-240)`

### Task 8: Feature vector (shared by training and live scoring)

Package: ms-core (no network) · Implements: Spec 01 §9.1, D-104, D-117, D-239, D-240

**Files:** Create `src/ms_core/domain/risk/features.py`; Test `tests/domain/risk/test_features.py`

**Interfaces:**
- Consumes: Tasks 6, 7; `ArchitectureAnalyzer.change_impact`, `DependencyGraph` (Plan 01).
- Produces: `FEATURE_SCHEMA_VERSION = "v1"`; `FEATURE_NAMES: tuple[str, ...]` (Global Constraints order); `FeatureVector(values: tuple[float, ...])` with `as_dict()`; `compute_features(git, base: str, head: str, base_graph, head_graph, changed: list[ChangedFile], author_email: str, history: HistoryIndex, as_of: datetime) -> tuple[FeatureVector, RawDeltas]`. `lines_added/deleted` and `files_touched` over supported files; `new_edges` = edges in head not in base whose source is a touched file (package targets included).

- [ ] **Step 1: Failing tests** — `test_feature_names_v1_order`; `test_compute_features_on_fixture_change` (asserts each of the 13 values on a hand-built 2-commit repo); `test_unsupported_files_ignored_in_size`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(risk): feature vector schema v1`

### Task 9: Dataset replay, data checks and the parity test

Package: ms-core (no network) · Implements: D-104, D-240 (mandatory parity test), design §5.6

**Files:** Create `src/ms_core/domain/risk/dataset.py`; Test `tests/domain/risk/test_dataset.py`

**Interfaces:**
- Consumes: Tasks 2, 4, 7, 8; `ArchitectureAnalyzer.build_graph/update_graph`.
- Produces: `Row(unit: str, merged_at: datetime, features: FeatureVector, label: int, confidence: str, deltas: RawDeltas)`; `DatasetStats(units: int, rows: int, bots: int, no_supported: int, jscpd_failures: int, by_kind: dict[str, int])`; `build_dataset(git, units, labels, cancelled) -> tuple[list[Row], DatasetStats]` (oldest first, graph kept incrementally, bots and units without supported files are not rows but still advance the graph); `check_dataset(rows, splits) -> None` raising `DataCheckFailed(reason)` per design §5.6; `live_features(git, base: str, head: str) -> FeatureVector` (fresh graphs, `HistoryIndex` built from `integration_units(git, base)`, author = head commit author, as_of = base committer date).

- [ ] **Step 1: Failing tests** — `test_training_live_feature_parity` (for every unit of a 15-commit fixture with squash, merge and direct commits, `build_dataset` row features == `live_features(git, unit.base, unit.sha)`); `test_bots_and_unsupported_units_not_rows`; `test_check_rejects_nan_and_duplicates`; `test_check_rejects_overlapping_splits`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(risk): dataset replay with training/live parity (D-240)`

### Task 10: Temporal splits

Package: ms-core (no network) · Implements: D-107, D-099, design §5.5

**Files:** Create `src/ms_core/domain/risk/split.py`; Test `tests/domain/risk/test_split.py`

**Interfaces:**
- Produces: `Splits(train: list[Row], validation: list[Row], test: list[Row], snapshot: datetime, window_days: int, t: datetime | None)`; `production_split(rows, snapshot, window_days) -> Splits`; `evaluation_split(rows, snapshot, window_days, test_share: float = 0.2) -> Splits`. Labelled = `merged_at <= snapshot − W`; ordering by `merged_at`, ties by input order; validation = last 20% of the training pool.

- [ ] **Step 1: Failing tests** — `test_production_split_excludes_last_window`; `test_production_validation_is_last_20_percent`; `test_evaluation_split_boundaries` (every train/val unit ≤ T − W; every test unit in (T, S − W]; nothing from (T − W, T]); `test_evaluation_test_share`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(risk): temporal splits (D-107)`

### Task 11: ModelTrainer (SMOTE, XGBoost, Platt, importance)

Package: ms-core (no network) · Implements: D-044, D-085, D-108, D-133, D-181, D-242, D-253, design §5.7, CD-4b `ModelTrainer`

**Files:** Create `src/ms_core/domain/risk/trainer.py`, `src/ms_core/domain/risk/model.py`; Test `tests/domain/risk/test_trainer.py`

**Interfaces:**
- Produces (`model.py`): `Calibration(a: float, b: float, n: int, positives: int, status: Literal["calibrated", "uncalibrated"], reason: str | None)` with `probability(margin: float) -> float` = `1 / (1 + exp(-(a·margin + b)))`; `TRAINING_PARAMS: dict` (Global Constraints values).
- Produces (`trainer.py`): `InsufficientHistory(Exception)` carrying `train_positives, validation_positives`; class `ModelTrainer` with `train(train_rows, validation_rows) -> xgboost.Booster` (checks 30/10, SMOTE on train, early stopping on un-resampled validation, truncation to best iteration), `calibrate(booster, validation_rows) -> Calibration`, `importance(booster, validation_rows) -> dict[str, float]` (mean |contribution| per feature, bias column dropped).
- Platt algorithm (not determined by the tests): Newton's method with backtracking on the cross-entropy of targets t₊ = (N₊+1)/(N₊+2), t₋ = 1/(N₋+2) against σ(A·m + B), starting at A = 0, B = log((N₋+1)/(N₊+1)), at most 100 iterations, converged when the gradient norm < 1e-10; uncalibrated reasons: `"too few validation positives"` (< 10), `"did not converge"`, `"slope A <= 0"`.

- [ ] **Step 1: Failing tests** — `test_insufficient_positives_raises_before_smote` (29 train positives → `InsufficientHistory(29, …)`); `test_smote_k_neighbors_guard`; `test_train_is_deterministic` (two runs → identical `save_raw("json")` bytes); `test_booster_truncated_to_best_iteration`; `test_platt_recovers_known_slope` (margins from a known σ(2m − 1) process, 5,000 points → A within 0.2 of 2); `test_platt_uses_smoothed_targets` (perfectly separable validation → finite A, B); `test_uncalibrated_when_slope_not_positive`; `test_uncalibrated_when_few_validation_positives`; `test_importance_has_every_feature_and_no_bias`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(risk): ModelTrainer with SMOTE, fixed XGBoost settings and Platt (D-133, D-253)`

### Task 12: Model files, manifest and atomic switch

Package: ms-core (no network) · Implements: D-083, D-109, D-197, D-217, D-241, CD-5 `ModelStorePort`, `ModelFileStore`

**Files:** Create `src/ms_core/ports/models.py`, `src/ms_core/adapters/model_files.py`, `src/ms_core/domain/risk/manifest.py`; Test `tests/adapters/test_model_files.py`

**Interfaces:**
- Produces: `RiskModel(version: str, schema_version: str, booster_json: bytes, calibration: Calibration, importance: dict[str, float], manifest: dict)`; `ModelStorePort` Protocol: `save(model: RiskModel, run_info: dict) -> None`, `activate(version: str) -> None`, `load_active() -> RiskModel | None`, `load_baseline() -> RiskModel`, `list_versions() -> list[str]`; `ModelFileStore(root: Path)` writing `<root>/models/<version>/{model.json, calibration.json, importance.json, manifest.json, run.json}` and the pointer `<root>/models/ACTIVE` via write-to-temp + `os.replace`; `activate` refuses an uncalibrated model (`ValueError`). `load_baseline()` reads `ms_core/baseline/` via `importlib.resources`. A model whose `schema_version != FEATURE_SCHEMA_VERSION` is refused by `load_active` (returns None and the caller falls back to the baseline, D-241). `build_manifest(...) -> dict` with every design §5.8 field.

- [ ] **Step 1: Failing tests** — `test_round_trip_is_byte_identical` (save, load, save to a second root → identical files except `run.json`); `test_activate_is_atomic_and_refuses_uncalibrated`; `test_schema_mismatch_not_loaded`; `test_manifest_has_required_fields`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(core): model files with atomic activation (D-197, D-217)`

### Task 13: TrainModel use case

Package: ms-core (no network) · Implements: FR14.5–FR14.10, D-180, D-249, D-251, D-263, CD-4b `TrainModel`

**Files:** Create `src/ms_core/usecases/train_model.py`; Test `tests/usecases/test_train_model.py`

**Interfaces:**
- Consumes: Tasks 2–12.
- Produces: `TrainingRun(id: str, trigger: Literal["onboarding", "retrain", "cli"], status: Literal["running", "succeeded", "failed"], started_at: datetime, model_type: str, training_changes: int, positives: int, reason: str | None, model_version: str | None)`; `TrainResult(run: TrainingRun, rows: list[Row])` (rows carry the deltas Plan 03 records as merge history, D-263); `TrainModel(git, store: ModelStorePort, window_days: int = 365).execute(run: TrainingRun, cancelled: Callable[[], bool], tip: str) -> TrainResult`. Steps: units → labels (check cancelled) → dataset (check during replay) → production split → data checks → train → calibrate → importance → (check cancelled) → save → activate if calibrated. Any failure or cancellation leaves the active model unchanged and nothing new saved; failure reasons are recorded on the run (FR14.9).

- [ ] **Step 1: Failing tests** — fixture repository generator `tests/usecases/fixtures.py` producing ~400 units with seeded bug-fix commits so that ≥ 30/10 positives exist; `test_train_model_succeeds_and_activates`; `test_cancelled_at_each_checkpoint_saves_nothing` (parametrised over 3 checkpoints); `test_failed_training_keeps_current_model`; `test_empty_history_insufficient` (no units labelled → failed, reason starts "insufficient history", counts recorded); `test_uncalibrated_model_saved_not_activated`.
- [ ] **Step 2–4:** FAIL → implement → PASS (`make test` green, offline guards included).
- [ ] **Step 5: Commit** `feat(usecases): TrainModel (FR14.5–14.10)`

### Task 14: Build and ship the bundled baseline

Package: scripts (network for cloning only) and ms-core (baseline files) · Implements: D-185, D-241, D-242, REL-5, FR14.4, design §5.9

**Files:** Create `scripts/build_baseline.py`; Create `backend/ms-core/src/ms_core/baseline/{model.json, calibration.json, importance.json, manifest.json}` (generated); Test `backend/ms-core/tests/test_bundled_baseline.py`

**Interfaces:**
- Consumes: `clone_for_training` (Task 5), Tasks 2–13 functions directly (pooled training is a script concern, not a use case).
- Script: `REPOSITORIES` = flask, requests, express, axios with their GitHub URLs, default branches and snapshot SHAs pinned in the file (filled once from the first run's tips, then never changed); per repository, units → labels → dataset → `production_split`; pool training and validation parts; `ModelTrainer`; must be calibrated or exit 2; write the four files plus a pooled manifest with per-repository sections.

- [ ] **Step 1: Failing test** — `test_bundled_baseline_schema_and_calibration` (files load via `ModelFileStore.load_baseline()`, schema == `FEATURE_SCHEMA_VERSION`, calibration status calibrated, A > 0, manifest lists the four repositories and not httpx).
- [ ] **Step 2: Run** → FAIL (no baseline files).
- [ ] **Step 3: Run** `python scripts/build_baseline.py` → files written; pin the SHAs; run it a second time → `git diff --stat` shows no change to the four files (byte-identical).
- [ ] **Step 4: Run** `make test` → PASS.
- [ ] **Step 5: Commit** `feat(baseline): bundled baseline from flask, requests, express, axios (D-185)`

### Task 15: Evaluation (Chapter 4.2 core table)

Package: evaluation (pandas allowed) · Implements: D-110, D-115, D-181, design §5.10, §8

**Files:** Create `evaluation/evaluate.py`; Outputs `evaluation/outputs/eval/{results.csv, per_repository.csv, calibration_*.png, reliability.csv, README.md}`; Test `evaluation/test_metrics.py` (pytest, pure functions)

**Interfaces:**
- Produces: pure functions in `evaluate.py`: `roc_auc(y, p)`, `pr_auc(y, p)`, `threshold_max_f1(y, p) -> float`, `prf(y, p, threshold) -> tuple[float, float, float]`, `brier(y, p)`, `reliability(y, p, bins=10) -> DataFrame`, `recall_at_effort(y, p, size, effort=0.2, density=False) -> float`.
- Runs, per repository (flask, requests, express, axios): repository-specific model (evaluation split, same trainer); generic leave-one-repository-out (other three, production split, pooled); size-only logistic regression on `log1p(lines_added + lines_deleted)`; majority class. A repository failing 30/10 in the evaluation split, or with < 10 test positives, is left out of the average with its counts and reason (design §5.10 call).

- [ ] **Step 1: Failing tests** — `test_roc_auc_known_values` (perfect ranking → 1.0, reversed → 0.0); `test_threshold_max_f1`; `test_brier_known`; `test_recall_at_effort_orders_by_probability_and_density`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Run** `python evaluation/evaluate.py --core` → core table (ROC-AUC, PR-AUC with positive rate, precision/recall/F1, Brier, calibration curves) written; every number in `README.md` comes from the CSVs.
- [ ] **Step 6: Commit** `feat(evaluation): D-115 core evaluation`
- [ ] **Step 7 (cut line, in order, each only if time allows):** `--w-sensitivity`, `--high-confidence`, `--time-slices`, `--effort`; each run commits its outputs; anything not run is listed in `README.md` as "not run".
