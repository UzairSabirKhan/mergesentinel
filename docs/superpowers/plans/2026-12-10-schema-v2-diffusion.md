# Feature Schema v2 (Diffusion Features) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Kamei's NS, ND and Entropy as risk features (schema v2), then decide v1 vs v2 by the pre-registered validation rule and report both on the D-107/D-115 protocol.

**Architecture:** The three features are computed in `compute_features` from the analysed `ChangedFile` list, so training and live scoring share one code path (D-117, D-240 parity). v1 is exactly the first 13 columns of a v2 row. `ModelTrainer` takes the feature names to train on, so one re-mining serves both schemas. The evaluation runs both, and a small script applies the adoption rule.

**Tech Stack:** Python 3.14, xgboost-cpu 3.4.1, numpy 2.5.5, pytest 9.2.0; pandas 3.1.2 in `evaluation/` only.

**Spec:** `docs/superpowers/specs/2026-12-10-schema-v2-diffusion-design.md` (approved 2026-12-10). Parent spec: `docs/superpowers/specs/2026-12-08-plan-02-risk-training-design.md`.

## Global Constraints

- ms-core: no network-capable imports; the static guard and the audit-hook guard stay green. No pandas, pickle, MLflow or `shap`.
- jscpd only as `jscpd --reporters json --output <tmp> --silent --no-tips <dir>`, run with `cwd` set to its temp folder.
- Feature order: the 13 v1 names unchanged, then `subsystems_touched`, `directories_touched`, `change_entropy`. `FEATURE_SCHEMA_VERSION = "v2"`.
- Entropy is raw (not divided by log₂ n), base 2 (approved).
- Adoption: v2 only if pooled-baseline validation PR-AUC (production split, W = 365) is strictly higher with v2 than v1. Test results for both are reported regardless. Never choose on test results.
- Time box: end of 2026-12-10, Asia/Riyadh. Anything not run is reported "not run".
- Commits as Uzair Sabir Khan with the session trailers; branch `feat/schema-v2-diffusion`. Never merge without Uzair's go-ahead.

## Review Focus

1. A change whose analysed files have no changed lines (binary or mode-only): entropy 0, and NS/ND still count the files.
2. A deleted file: its old path's directory and subsystem count.
3. A file renamed across directories: only the head path counts.
4. Files at the repository root: subsystem and directory `.`.
5. A change with no analysed files (possible in live scoring): all three are 0.0.

Each line is pinned by a test in Task 1.

---

### Task 1: Diffusion features in the core (ms-core; network imports forbidden; D-117, D-240)

**Files:**
- Modify: `backend/ms-core/src/ms_core/domain/risk/features.py`
- Test: `backend/ms-core/tests/domain/risk/test_features.py`

**Interfaces:**
- Produces: `FEATURE_SCHEMA_VERSION = "v2"`; `FEATURE_NAMES` (16 names, order above); `V1_FEATURE_NAMES = FEATURE_NAMES[:13]`; `diffusion(files: list[ChangedFile]) -> dict[str, float]` with keys `subsystems_touched`, `directories_touched`, `change_entropy`.

- [ ] **Step 1: Update the schema test, and write the diffusion tests**

`test_schema_names_and_order` asserts `FEATURE_SCHEMA_VERSION == "v2"`, the 16 names in order, and `V1_FEATURE_NAMES == FEATURE_NAMES[:13]`. Then, with `ChangedFile` built by keyword (`path`, `old_path`, `added`, `deleted`, `status`):
- `test_diffusion_counts_subsystems_and_directories`: `lib/a.js` (3, 1), `lib/router/b.js` (1, 1), `test/c.js` (2, 0), `index.js` (1, 0) → subsystems 3.0 (`lib`, `test`, `.`), directories 4.0 (`lib`, `lib/router`, `test`, `.`).
- `test_diffusion_entropy_is_raw_base2`: two files with 4 and 4 changed lines → 1.0; four files with equal lines → 2.0; one file → 0.0. `pytest.approx`.
- `test_diffusion_zero_changed_lines`: two files with (0, 0) → entropy 0.0, directories counted (Review Focus 1).
- `test_diffusion_deleted_and_renamed_paths`: deleted `old/x.js` (status `D`) counts `old`; renamed `a/y.js` → `b/y.js` counts `b` only (Review Focus 2, 3).
- `test_diffusion_no_files`: `diffusion([])` → all 0.0 (Review Focus 5).

- [ ] **Step 2: Run and see them fail**

Run: `.venv/bin/python -m pytest backend/ms-core/tests/domain/risk/test_features.py -q -o addopts=""`
Expected: FAIL (`ImportError: diffusion` / version `"v1"`).

- [ ] **Step 3: Implement `diffusion` and append it to the feature values in `compute_features`, called with the `supported` list**

Path per file: `c.path` (the old path for status `D`, as `ChangedFile` already gives it). Directory is `PurePosixPath(path).parent` as a string (`"."` at the root); subsystem is the first path segment, or `"."` for a root file. Entropy is over files with `added + deleted > 0`.

- [ ] **Step 4: Run the feature tests, the parity test and the whole ms-core suite**

Run: `make test`
Expected: everything passes except `tests/test_bundled_baseline.py` (schema mismatch until Task 4). Note that failure in the ledger; Task 4 resolves it.

- [ ] **Step 5: Commit** — `feat(risk): diffusion features NS, ND, entropy (schema v2)`

### Task 2: Trainer on a chosen column set (ms-core; network imports forbidden)

**Files:**
- Modify: `backend/ms-core/src/ms_core/domain/risk/trainer.py`
- Test: `backend/ms-core/tests/domain/risk/test_trainer.py`

**Interfaces:**
- Consumes: `FEATURE_NAMES`, `V1_FEATURE_NAMES` (Task 1).
- Produces: `ModelTrainer(feature_names: tuple[str, ...] = FEATURE_NAMES)`. Rows keep all 16 values; the trainer uses the named columns, in `FEATURE_NAMES` order, for `train`, `calibrate` and `importance`.

- [ ] **Step 1: Write `test_trainer_on_v1_columns_ignores_the_rest`.** Rows where only the last three columns carry the label signal. `ModelTrainer(V1_FEATURE_NAMES)` gives a booster whose `feature_names == list(V1_FEATURE_NAMES)` and an importance with exactly those 13 keys. Changing the last three values leaves its predictions unchanged. `ModelTrainer(("x",))` raises `ValueError`.
- [ ] **Step 2: Run** → FAIL (`TypeError: unexpected argument`).
- [ ] **Step 3: Implement.** Column indices come from `FEATURE_NAMES.index(name)`. Unknown names raise `ValueError`.
- [ ] **Step 4: Run** `make test` → same result as after Task 1.
- [ ] **Step 5: Commit** — `feat(risk): ModelTrainer trains on a chosen feature set`

### Task 3: Evaluation for both schemas and the adoption script (evaluation/; pandas allowed)

**Files:**
- Modify: `evaluation/evaluate.py`, `evaluation/compare_windows.py`
- Create: `evaluation/compare_schemas.py`
- Test: `evaluation/test_metrics.py`

**Interfaces:**
- Consumes: `ModelTrainer(feature_names)` (Task 2), `pr_auc` (existing).
- Produces:
  - `evaluate.py --columns {v2,v1}`: default v2. v1 writes to `outputs/eval-v1` and `outputs/eval-W180-v1`. Only the XGBoost models (repository-specific, generic) use the column set; size-only and majority are unchanged.
  - `compare_windows.py --columns {v2,v1}` writes `w_sensitivity[-v1].{csv,md}`.
  - `adoption_decision(v1_pr_auc: float, v2_pr_auc: float) -> str`, returning `"v2"` only when v2 is strictly higher.
  - `python -m evaluation.compare_schemas` writes `outputs/schema_v2/adoption.{csv,md}`: per schema, pooled validation rows and positives, validation PR-AUC and ROC-AUC (calibrated probabilities), calibration status, best iteration, and the decision.

- [ ] **Step 1: Write `test_adoption_requires_strictly_higher_validation_pr_auc`.** `adoption_decision(0.30, 0.31) == "v2"`; equal values → `"v1"`; lower → `"v1"`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest evaluation/test_metrics.py -q -o addopts=""` → FAIL (module not found).
- [ ] **Step 3: Implement the three files.** `compare_schemas` builds the pooled production split exactly as `scripts/build_baseline.py` does (W = 365, same repositories), so the v2 figures equal the shipped baseline's.
- [ ] **Step 4: Run the evaluation tests and `make lint`** → pass and clean.
- [ ] **Step 5: Commit** — `feat(evaluation): v1/v2 columns and the pre-registered adoption rule`

### Task 4: Re-mine, decide, regenerate (data run)

- [ ] **Step 1: Re-mine.** Run `python -m evaluation.datasets flask requests express axios`, then the same with `--window 180`. Expected: exit 0. Per repository, the row counts and positives equal those in the Plan 02 ledger (only columns changed).
- [ ] **Step 2: Identity check.** Run `python -m evaluation.evaluate --columns v1 --extras high-confidence time-slices effort`. Expected: `outputs/eval-v1/results.csv` is byte-identical to `git show feat/plan-02-risk-training:evaluation/outputs/eval/results.csv`. If not, stop and debug: the v1 path must not have changed.
- [ ] **Step 3: Adoption.** Run `python -m evaluation.compare_schemas`. Ledger the decision line verbatim, before looking at any v2 test result.
- [ ] **Step 4: Regenerate everything.** Run `evaluate` for v2 with the extras, both schemas at `--window 180`, and `compare_windows` for both.
- [ ] **Step 5: Rebuild the bundled baseline as v2** with `python -m scripts.build_baseline`, twice; the outputs must be byte-identical. This is done on this branch either way, so its suite stays green; the adoption decision only decides whether the branch is merged.
- [ ] **Step 6: Run** `make test`. Expected: all pass, `test_bundled_baseline` included.
- [ ] **Step 7: Commit** — `chore(evaluation, baseline): schema v2 data run and adoption decision`, then push.
