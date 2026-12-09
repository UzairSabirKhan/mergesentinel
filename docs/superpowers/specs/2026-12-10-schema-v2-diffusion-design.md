# Feature schema v2: diffusion features (short design)

Status: approved by Uzair 2026-12-10 (entropy kept raw). Size: a small change (short design, no
builder check).

## Intent

The Plan 02 evaluation shows that no model beats size-only at ranking. D-240 and the skills
guide record diffusion features ("directories touched, change entropy") as the option to use if
pilot results are weak. Uzair chose option (c): report honestly (done) and test diffusion
features as schema v2. The question is whether how widely a change is spread adds signal beyond
its size.

## Goals, non-goals, anti-goals

- Goal: three features added to the 13 of v1, the same rows re-mined, and v1 against v2 reported
  on the same evaluation protocol (D-107, D-115).
- Non-goals: no labelling changes, even though the hand checks show label noise (express:
  12/22 = 54.5% strict among fixes that can produce labels). No other feature changes, no tuning.
- Anti-goal: choosing v1 or v2 by looking at test results.

## Decided by Uzair (2026-12-10)

- Order: v2 first, time-boxed to the end of 2026-12-10 (Asia/Riyadh). Plan 03 follows. If the
  time box runs out, Plan 03 starts on v1 and v2 is reported "not run".
- Adoption rule: v2 is adopted only if the pooled baseline's validation PR-AUC
  (production split, the validation set the baseline is calibrated on) is strictly higher with v2
  than with v1. Test results for both are reported either way.

## Features (Kamei et al. 2013 diffusion dimension)

All are computed over the same file set as `lines_added` and `files_touched`: the analysed files
of the change (`is_analysed`, D-195 generated-file rule). They come only from the (base, head)
pair (D-117), so the training/live parity test covers them unchanged.

| Name | Kamei | Definition |
|---|---|---|
| `subsystems_touched` | NS | Distinct first path segments. A file at the repository root counts as subsystem `.` |
| `directories_touched` | ND | Distinct parent directories (`.` for the root) |
| `change_entropy` | Entropy | −Σ pₖ log₂ pₖ, pₖ = (addedₖ + deletedₖ) / Σ(added + deleted) over files with at least one changed line; 0 when that sum is 0 or there is only one such file |

NF already exists as `files_touched`. Paths: the head path, or the old path for a deleted file.

My calls (correct any):
- Entropy is not normalised by log₂ n (confirmed by Uzair). Normalised variants exist, and I could not confirm which
  one Kamei used. `files_touched` already carries n, and a tree model can combine the two.
- Binary files count as zero changed lines, as they do in `lines_added`.

## How it is built

- On a new branch `feat/schema-v2-diffusion` from `feat/plan-02-risk-training`, TDD as before.
- `FEATURE_SCHEMA_VERSION = "v2"`. The three names are appended after the 13 of v1, so v1 is
  exactly the first 13 columns of a v2 row.
- The adoption comparison trains the pooled baseline twice from the same v2 rows: once on all 16
  columns, once on the first 13. Same parameters, seeds and splits.
- Re-mine at W = 365 and W = 180. The cache key's code digest invalidates the v1 rows by itself.
  Regenerate the core table and the four extras for v1 and v2.
- If v2 is adopted: rebuild the bundled baseline as v2 (byte-reproducible). The D-241 schema
  check then rejects any stored v1 model and falls back to the baseline.
- If v2 is not adopted: the branch is not merged into the Plan 02 branch. The comparison outputs
  are committed on it, and Chapter 4.2 reports the negative result.

## Left to the builder

Test names, helper structure, and where the v1-versus-v2 comparison script lives (in
`evaluation/`, pandas allowed).
