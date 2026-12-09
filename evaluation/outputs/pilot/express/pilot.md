# express mining pilot

Repository: https://github.com/expressjs/express @ 43fca52d28a422c8be48fd489cbd4f2d6152bab6 (snapshot 2026-11-02T20:15:26+00:00), D-103 clone.

## History
- First-parent units: 3916; by kind: {'single': 3345, 'merge': 382, 'squash': 189}
- Training rows (non-bot, touching supported files): 2624
- Single-parent share (squash + single): 0.902

## Labelling (no window limit)
- Bug-fix units: 417 (hand-check sample: fix_sample.csv, 30 lines)
- Blamed lines: 3321; unmapped: 0 (0.000%)
- Reverts found: 18; formats: {'Revert "…"': 18}
- Introduce-to-fix delay (days), 809 pairs: p50 67.6, p75 184.3, p90 662.7
- Share of pairs within 90 / 180 / 365 days: 0.546 / 0.748 / 0.831

## Positives by window (rows only; spec minimums 30 train / 10 validation)

|   W |   labelled_rows |   positives |   prod_train_pos |   prod_val_pos |   eval_train_rows |   eval_train_pos |   eval_val_pos |   eval_test_rows |   eval_test_pos |   rows_lost_to_gap |
|----:|----------------:|------------:|-----------------:|---------------:|------------------:|-----------------:|---------------:|-----------------:|----------------:|-------------------:|
|  90 |            2616 |         343 |              297 |             46 |              1550 |              261 |             24 |              523 |              46 |                155 |
| 180 |            2610 |         435 |              377 |             58 |              1511 |              332 |             24 |              521 |              58 |                200 |
| 365 |            2595 |         469 |              406 |             63 |              1216 |              310 |             43 |              518 |              63 |                557 |

## V-19
- git-common-dir from the bare repository: /home/claude/data/express.git
- git-common-dir from a worktree: /home/claude/data/express.git
- Same: True

## Timings (seconds)

|                 |   seconds |
|:----------------|----------:|
| clone           |       1.6 |
| units           |       1.1 |
| row_filter      |      24.2 |
| label_unlimited |      17.7 |
| label_W90       |      15.2 |
| label_W180      |      16.9 |
| label_W365      |      17.7 |
