# Plan 03 measured run on encode/httpx (PER-9, PER-10, FR16.9)

Generated from the files captured by `/tmp/p03run/run3.sh` on 2026-12-10, after the final-review fixes (commit 97b4858). The blocks below are the captured files, not retyped.

- Repository: full non-bare clone of `/home/claude/data/httpx.git`, `origin/HEAD` → `origin/master` (e347fb5, 1529 commits).
- Change analysed: branch `demo/timeout-helper`, one commit (532382d Keep Authorization on redirects between loopback hosts): 2 files changed, 17 insertions(+), 2 deletions(-).
- Every command ran under `unshare -rn` (a network namespace with only an unconfigured loopback) and with `--model-dir` pointing at a fresh folder, so the first `retrain` replayed the whole history.
- httpx has no `ms-config.yaml`: no APL policies applied. This run measures risk, CDI, degradation, history recording and timing, not violations, erosion or custom rules (those are covered by the test suite only). Per-merge policy evaluation cost is therefore not in the PER-9 figure; re-measure on the demo repository with its policy.

## Timings

```
retrain exit=0 seconds=67.454463408
analyze exit=0 seconds=8.057880680
analyze (second run) exit=0 seconds=7.277022796
retrain (second run) exit=0 seconds=59.746884771
```

| Requirement | Limit | Measured | Result |
|---|---|---|---|
| PER-9 retrain (first, full replay) | 20 min | 67.5 s | pass |
| PER-10 analyze | 5 min | 8.1 s | pass |

## Environment

msentinel interpreter: Python 3.14.6 (`.venv`); the `python3` line below is the system interpreter, which did not run msentinel.

```
## environment
Linux 6.18.44-fc-v1478 x86_64
2
Python 3.13.18
git version 2.43.0
97b4858
## network inside namespace
Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo:       0       0    0    0    0     0          0         0        0       0    0    0    0     0       0          0
```

## `msentinel retrain` output

```
Retrained on origin/master (e347fb5): 1421 integration commits
Model in use: baseline
  baseline kept: 98 training / 8 validation positives (minimum 30 / 10)
Labelled positives: 106 (minimum 30 training / 10 validation)
Calibration: calibrated (bundled baseline)
Model age: 1 day
Merges recorded: 1421 new, 1421 in history
Degradation (30 days to 2026-11-26): Stable
Erosion (30 days): no eroding layer pairs
```

stderr: (empty)

## `msentinel analyze` output

```
Base: origin/master (merge base e347fb5)  Model: baseline, 1 day old
Risk: 0.09 (Low)
  change_impact = 0.879         -0.70
  file_age_days = 689           -0.47
  delta_duplication = -0.00202  +0.40
Change Impact Score: 0.88
New violations: 0
CDI delta: -0.07 (Limited Debt Mode, provisional)
PR Quality Category: Medium
Exit status: 0 (no new violations)
```

stderr: (empty)

## `msentinel retrain` output (second run)

```
Retrained on origin/master (e347fb5): 1421 integration commits
Model in use: baseline
  baseline kept: 98 training / 8 validation positives (minimum 30 / 10)
Labelled positives: 106 (minimum 30 training / 10 validation)
Calibration: calibrated (bundled baseline)
Model age: 1 day
Merges recorded: 0 new, 1421 in history
Degradation (30 days to 2026-11-26): Stable
Erosion (30 days): no eroding layer pairs
```

stderr: (empty)

The second `analyze` printed byte-identical output (identical), REL-5.

## Degradation states before and after the final-review decisions

Counted from the stored `merge_records` of each run (1,421 merges; 782 have no measured change). Before both decisions, the first run stored 1,286 `sudden_degradation_event` rows.

| Stored 30-day state | (a) only: no-change merges excluded, window rule | Final: (a) + per-merge sudden |
|---|---|---|
| sudden_degradation_event | 770 | 58 |
| gradually_degrading | 0 | 58 |
| improving | 51 | 64 |
| stable | 545 | 1186 |
| null | 55 | 55 |

## Reading notes

- The repository-specific model was not adopted: 98 training / 8 validation positives, below the 10-validation minimum, so the bundled v2 baseline scored the change (exit 0, the agreed "Succeeded" rule).
- The second retrain recorded 0 new merges: no duplicated history or ledger rows (Review Focus 3).
- "PR Quality Category: Medium" for a Low-risk change with no violations is the approved worst-band rule: the change's CDI (-0.07) is above the median CDI of merges with measured changes, so the CDI band is fair. A change that adds a function usually is.
