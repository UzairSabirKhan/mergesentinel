# Plan 02 design: risk-model training and the bundled baseline

Date: 2026-12-08 · Owner: Uzair (Modules 3 and 4; Module 9 FE-4) · Status: APPROVED by Uzair 2026-12-09 (with the cut line in §8)
Spec it extends: `docs/specs/01-core-and-cli.md` §8–§9 (all values accepted 2026-12-07).
Decision-log anchors: D-040–D-044, D-082, D-085, D-099–D-101, D-103–D-111, D-115, D-133,
D-137, D-180, D-181, D-185, D-197, D-217, D-240–D-243, D-249, D-251, D-253, D-263.

## 1. Intent

The demo on 2026-12-14 must show a risk score produced by a **real, trained, calibrated model**
(Uzair, 2026-12-07). D-198 also counts FR14.4–14.10 (baseline use, labelling, retraining,
calibration, importance, failure handling, run record) as demo FRs, and Chapter 4.2 (training
results, mandatory) is uploaded on 2026-12-13. So the training pipeline that was planned for
later comes first: scoring cannot be built or shown without a model to score with.

"Good training" (Uzair): results may be below target and are reported as measured and labelled
preliminary, but the method must be sound: no leakage, checked data, fair baselines,
reproducible, calibration verified.

## 2. Goals, non-goals, anti-goals

Goals:
1. A tested training pipeline in `ms-core` (`TrainModel`, `ChangeLabeller`, `ModelTrainer`,
   feature extraction) that `msentinel retrain` and the hosted training task will call unchanged.
2. A bundled baseline model (flask, requests, express, axios), calibrated, with manifests,
   committed under `ms-core`, plus a script that rebuilds it.
3. An httpx pilot run first, which measures the values the log leaves "after the pilot".
4. An evaluation run per D-115 / D-110 whose tables and curves feed Chapter 4.2.

Non-goals (Plan 03): live scoring output in `msentinel analyze`, CDI standardisation and states,
PR Quality Category, SQLite storage, the `retrain` CLI command itself, merge recording (D-263
replay records are produced as data here and stored in Plan 03), custom-rule runner, reviewers,
the transitive-deny speed fix, E005. Hyperparameter search (Uzair chose fixed settings).

Anti-goals (would make this a failure even if it "works"):
- Any feature that uses information from after the base commit (leakage), or a test period
  whose labels are incomplete.
- Two implementations of feature extraction (training vs live) that can drift (D-240).
- A shipped model that is uncalibrated, or not byte-reproducible from the script (REL-5).
- Numbers in the report that did not come from an executed run.

## 3. Constraints (fixed by the log; not reopened)

- Change unit = integration commit on first-parent history; rebase merges give one unit per
  commit, fraction recorded (D-082). Training pair: base = first parent, head = commit (D-117).
- Labels (D-099, D-100, D-101, D-042, D-043): bug fixes from `git log` messages with the
  keywords `fix, bug, patch, hotfix, defect, error, crash` or `fixes #N`, excluding messages
  that contain `refactor, style, format, lint, cleanup, rename, docs, chore` and messages that
  start with `Revert`. SZZ-inspired: `git blame -w -M -C` at the fix's parent over the lines
  the fix deleted or changed; introducers with fewer than 3 non-blank changed lines are dropped.
  Revert-based: a unit reverted within 14 days (≤ W). Positive if either fires; confidence high
  if both. Only fixes within W of the introducing unit's merge count. Hand-checked precision
  sample and a negative audit (D-101) are evaluation tasks.
- Features: spec §9.1 schema v1, all from the (base, head) pair and `git log`, time measured
  from the base commit's committer date (D-240); authors per D-243 through `.mailmap`;
  raw deltas, never the weighted CDI (D-105); no violation features (D-098).
- Temporal protocol (D-107): train on units merged by T − W; validation window for calibration
  and threshold; test after T excluding the last W; W sensitivity; threshold on validation only.
- SMOTE on training only (D-044); Platt on un-resampled validation margins, smoothed targets,
  A > 0 else Uncalibrated and never activated (D-133, D-242, D-253).
- Explanations and importance from `pred_contribs=True` on the margin (D-085, D-181).
- Models as XGBoost JSON + calibration JSON + feature-schema version; never pickle (D-083,
  D-197); atomic, versioned switch (D-217); manifest per repository (D-109).
- Cooperative cancellation via `cancelled()` (D-249); failed run keeps the current model (D-180).
- pandas only outside `ms-core` / `ms-cli` (skills guide B4).

## 4. Approaches considered

- **A. One code path, core-first — chosen by Uzair (2026-12-08).** All pipeline stages are
  `ms-core` code with tests; `scripts/build_baseline.py` and `evaluation/` are thin callers.
  Parity with live scoring holds by construction; the cost is that real numbers arrive after the
  core stages pass their tests.
- B. Prototype in pandas scripts, then port. Faster first numbers, but two implementations of
  the features (the D-240 risk) and a rewrite into a pandas-free core. Rejected.
- C. Train only on Uzair's machine. Adds a hand-off per run for no gain, since the script is
  reproducible. Dropped.

## 5. The design

### 5.1 Where things live

```
backend/ms-core/src/ms_core/
  domain/history/units.py        integration units (D-082) and authors (D-243)
  domain/history/features.py     history features (author_*, file_*)
  domain/debt/measure.py         ΔComplexity (Lizard), ΔDuplication (jscpd), ΔCoupling
  domain/risk/features.py        RiskScorer.features(...) -> FeatureVector (schema v1)
  domain/risk/labelling.py       ChangeLabeller: bug_fixes, szz_introducers, revert_introducers, label
  domain/risk/dataset.py         replay -> rows (one per unit), data checks
  domain/risk/split.py           temporal split (production and evaluation modes)
  domain/risk/trainer.py         ModelTrainer: train (SMOTE + XGBoost), calibrate (Platt), importance
  domain/risk/model.py           RiskModel, Calibration, Manifest (JSON round-trip)
  ports/models.py                ModelStorePort (save, load_active, load_baseline, activate)
  adapters/model_files.py        ModelFileStore (directory of JSON files, atomic switch)
  usecases/train_model.py        TrainModel.execute(run, cancelled) -> TrainingRun
  baseline/                      bundled baseline: model.json, calibration.json, manifest.json
scripts/build_baseline.py        clone pinned snapshots, run TrainModel pooled, write baseline/
evaluation/                      pilot.py, evaluate.py (pandas allowed), outputs/ (CSV, PNG)
```

Class and operation names follow CD-4b and D-251 (`ChangeLabeller`, `ModelTrainer`,
`TrainModel`, `TrainingRun`), converted to Python naming.

### 5.2 The pilot (first task)

On encode/httpx (D-185 demo repository), cloned per D-103. It measures and writes to
`evaluation/outputs/pilot/`:
- unit counts by integration type (squash / merge / rebase) and the rebase fraction (D-082);
- bug-fix count and a 30-message sample for the hand-checked precision check (D-101);
- the SZZ unmapped fraction (blamed lines whose commit maps to no unit) (V-10);
- revert message formats found (V-10);
- the introduce-to-fix delay distribution (median, 75th, 90th percentile) (D-099);
- positives available under W ∈ {90, 180, 365} days, and data lost to the D-107 gaps;
- wall-clock time per stage (PER-9's 20 min; D-252's hard limit).
- `git rev-parse --git-common-dir` from a worktree (V-19).

**Decision point:** W = 365 and the 30/10 minimums (spec §9.3) stay unless the pilot shows
they are unworkable (for example, the W gaps leave fewer than the minimum positives). Any
change is brought to Uzair before it is used. V-21 (does httpx meet the minimum for its own
model?) is answered here.

### 5.3 Features

Exactly spec §9.1 schema v1, version string `"v1"`. One function computes a feature vector from
`(git, base, head, base_graph, head_graph, changed)`; training replay and live scoring both call
it (D-240). Replay walks units oldest first and keeps the dependency graph incrementally
(`ArchitectureAnalyzer.update_graph`, D-104). History features use only commits reachable from
the base and dated before the base's committer date.

ΔComplexity: Lizard cyclomatic complexity summed over touched supported files, head minus base,
on source text read through git (no checkout). ΔDuplication: jscpd over the touched files'
base and head snapshots in two temporary folders (spec §8, U-11 demo choice); a jscpd failure
or timeout gives the feature value 0 and is counted in the manifest, never a crashed run.

### 5.4 Labelling

`ChangeLabeller` per §3, with these calls (marked **[call]**, made from D-082/D-099/D-117; check
them while reading):
- **[call] A fix is an integration unit, not a branch commit.** Its message is matched on one
  line: squash and rebase units use the subject; merge units use the pull-request title line of
  the body (GitHub's default "Merge pull request #N from …" subject is ignored, because the
  branch name would trigger keywords). Keywords and exclusions are checked on that same line, so
  a squashed "* docs" bullet cannot exclude a real fix. The fix is dated at its merge; blame
  runs at the unit's first parent over the lines the unit's diff deleted or changed.
- **[call] Only supported files are blamed and counted** (`.py .js .jsx .ts .tsx`, D-165); test
  files inside them are kept. The < 3 non-blank changed lines rule (D-043) is applied to the
  introducing unit's changes in supported files.
- **[call] Rows:** units that touch no supported file are not rows (no features to learn from);
  in live scoring such a change gets no risk score and the report says "no supported files
  changed" (Plan 03). Units authored by bots (`[bot]` in the name, or `dependabot`, `renovate`)
  are not rows (D-109 bot filter) but stay in other authors' history counts.

Blamed commits are mapped to units through a commit → unit index
(a merge unit owns every commit in `merge^1..merge^2`). Each positive records which strategy
fired and the fix that caused it. Output per unit: `label ∈ {0,1}`, `confidence ∈ {high, low,
none}`, the first fix date. The labelling time limit per fix is left to the builder.

### 5.5 Splits

Let S be the snapshot commit's committer date. Only units merged at or before S − W are
labelled (their window is complete).
- **Production (`retrain`, baseline):** labelled units in time order; the last 20% form
  validation, the rest training. No test set.
- **Evaluation:** T is placed so that the test period (T, S − W] holds 20% of labelled units;
  training and validation are units merged by T − W, validation being their last 20%; units in
  (T − W, T] are not used. Every boundary is asserted by tests.

Units are ordered by merge (committer) date, ties broken by first-parent order.

### 5.6 Data checks (before training; a failed check stops the run with its reason)

Finite numeric features only (no NaN or ±inf); one row per unit; no unit in two splits; every
training unit merged before every validation unit; positives ≥ 30 in training and ≥ 10 in
validation (FR14.6, D-180), else "insufficient history" with the counts; the positive rate of
each split is written to the manifest.

### 5.7 Training (fixed settings, Uzair's choice (a), written before any data is seen)

| Setting | Value | Why |
|---|---|---|
| objective / metric | `binary:logistic` / `logloss` on validation | probabilistic output for Platt |
| booster, tree method | `gbtree`, `hist` | standard CPU method |
| `max_depth` | 4 | shallow trees for small positive counts |
| `eta` | 0.05 | moderate learning rate |
| `min_child_weight` | 5 | avoids leaves fitted to a few SMOTE points |
| `subsample`, `colsample_bytree` | 0.8, 0.8 | mild regularisation |
| `lambda` | 1.0 | XGBoost default L2 |
| rounds | up to 1000, early stopping after 50 without validation improvement | |
| `scale_pos_weight` | not used | SMOTE already balances; both would double-count |
| `seed`, `nthread` | 42, 1 | reproducibility (REL-5); single thread avoids order effects |
| SMOTE | `k_neighbors = min(5, positives − 1)`, `random_state = 42` | spec §9.3 |

Early stopping and Platt calibration both use the validation window; that reuse is disclosed in
Chapter 4.2. Platt: 1-D logistic fit of validation labels on validation margins with targets
(N₊+1)/(N₊+2) and 1/(N₋+2), no penalty; Uncalibrated if fewer than 10 validation positives, no
convergence, or A ≤ 0 (D-253). Global importance = mean |TreeSHAP| on validation (D-181).

### 5.8 Saving

`ModelFileStore` writes `model.json` (XGBoost JSON), `calibration.json` (A, B, n, positives,
reason if uncalibrated), `manifest.json`, into a new version directory, then switches the active
pointer with an atomic rename (D-217). Manifest (D-109): repository URL, snapshot SHA and date,
W, T (evaluation), tool and library versions, all settings above, seed, feature-schema version,
unit counts by type, rebase fraction, positives by confidence, unmapped fraction, positive rate
per split, jscpd failures. **[call]** Timings go in a separate `run.json`, so the model,
calibration and manifest files can be byte-identical across rebuilds (REL-5).

### 5.9 Bundled baseline

`scripts/build_baseline.py` clones pallets/flask, psf/requests, expressjs/express and axios/axios
(D-185) at snapshot SHAs recorded in the script (chosen once when first run, then fixed), runs
the production split per repository, pools the training parts and the validation parts, trains
once, and writes `ms_core/baseline/`. The baseline must be Calibrated (D-242) or the build fails.
httpx is never in it (D-185). Rebuilding with the same snapshots gives byte-identical files.

### 5.10 Evaluation (Chapter 4.2 and 2.7.3)

`evaluation/evaluate.py` (pandas) runs, per evaluation repository:
- repository-specific model (evaluation split);
- generic baseline leave-one-repository-out (trained on the other three, tested on this one's
  test period) (D-110);
- size-only (logistic regression on log(1 + lines added + deleted)) and majority-class (D-115).

Metrics: ROC-AUC, PR-AUC with the positive rate, precision, recall, F1, and an effort-aware
metric; per repository and averaged; by time slice; on all labels and on high-confidence labels.
Calls:
- **[call] Threshold:** the one that maximises F1 on the validation window (D-107: chosen on
  validation only).
- **[call] Effort-aware:** recall at 20% of changed lines, changes ranked by predicted
  probability (the order the product shows); the size-normalised (Kamei-style) ranking is also
  reported as a second column so neither choice hides the other.
- **[call] Time slices:** 3 equal-count slices of the test period (D-110 "after the pilot"; the
  pilot may justify fewer).
- **[call] High-confidence (D-100):** the same model, evaluated on the test period with
  low-confidence positives removed; not retrained. Reported only if at least 10 positives remain.
- **[call] Leave-one-repository-out:** the other three repositories contribute all their
  labelled data (production split). Different repositories share no history, so calendar overlap
  is not leakage.
- **[call] A repository that fails 30/10 in the evaluation split, or has fewer than 10 test
  positives, is left out of the average and reported with its counts and the reason;** the
  average states how many repositories it covers. Minimums are never relaxed for evaluation. Calibration: reliability curve with 10
bins and Brier score on the test period. W sensitivity: rerun at the pilot's alternative W.
Everything is written to `evaluation/outputs/` as CSV and PNG; nothing is typed by hand.

### 5.11 Testing (report 5.1–5.5; skills guide B3, no coverage target)

- 5.1 unit: labelling keyword and exclusion rules, `fixes #N`, `Revert` prefix, < 3-line drop,
  confidence union; unit detection per integration type; author per D-243; split boundaries;
  data checks; SMOTE guard; Platt smoothed targets and the three Uncalibrated conditions; JSON
  round-trip of model, calibration and manifest.
- 5.3 business rules: decision tables for label confidence and for Calibrated / Uncalibrated.
- 5.4 integration: training/live feature parity (D-240, mandatory); full `TrainModel` run on a
  generated fixture repository with known bug-introducing commits (expected labels asserted);
  cancellation at each checkpoint saves nothing (D-249); failed run keeps the active model.
- 5.5 automated: bundled-baseline CI test (schema version equals the scorer's, calibration
  present, D-241/D-242); reproducibility test (two runs → byte-identical files);
  no-network-imports test still passes with the new dependencies (static scan + audit hook).
- Manual and recorded: the pilot and the evaluation runs (commands and outputs kept).

## 6. Left to the builder

File-level decomposition inside §5.1; Lizard and jscpd invocation details (verified by running
them); the fixture repository's contents; how blame is batched for speed; the labelling time
limit per fix; plot styling; exact pinned versions of xgboost, numpy, scikit-learn (or scipy for
the Platt fit), imbalanced-learn, lizard and jscpd, each checked for Python 3.14 wheels on
Ubuntu 24.04 and Windows 11 and for wheelhouse size (xgboost's wheel size, and whether a
CPU-only distribution exists, must be checked before it enters the wheelhouse).

## 7. Known risks

- **The D-107 gaps cost data.** With W = 365, a year at the end of history and a year between
  training and test are unusable. On httpx-sized histories this may push positives below the
  minimums; the pilot quantifies it before anything else is built on it.
- **XGBoost determinism** with `hist` and one thread is expected but not yet verified on both
  operating systems; the reproducibility test checks it on Linux, Windows is unchecked (V-13).
- **Evaluation set**: D-185's TypeScript-first repository is not chosen, and licences are
  unchecked (V-15). The baseline uses the four named repositories; the fifth is out of scope here.

## 8. Priorities and cut line (Uzair, 2026-12-09)

Must exist by 2026-12-13: the httpx pilot; the bundled baseline, built and calibrated; the core
comparison table (repository-specific vs generic leave-one-repository-out vs size-only vs
majority; ROC-AUC and PR-AUC per repository and averaged; calibration curve and Brier score).
Checkpoint: once the baseline is committed, Plan 03 starts; evaluation runs alongside.
Cut first, in this order, if late: W sensitivity, high-confidence subset, time slices,
effort-aware metric. Each cut is stated in Chapter 4.2 as not run, never estimated.
httpx's own model needs no extra work here: if V-21 says it qualifies, the demo trains it with
`msentinel retrain` (Plan 03) through this pipeline.
