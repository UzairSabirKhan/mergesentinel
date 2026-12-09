# express mining pilot

Repository: https://github.com/expressjs/express @ 43fca52d28a422c8be48fd489cbd4f2d6152bab6 (snapshot 2026-11-02T20:15:26+00:00), D-103 clone.

## History
- First-parent units: 3916; by kind: {'single': 3345, 'merge': 382, 'squash': 189}
- Training rows (non-bot, touching supported files): 2624
- Single-parent share (squash + single): 0.902

## Labelling (no window limit)
- Bug-fix units: 401 (hand-check sample: fix_sample.csv, 30 lines)
- Blamed lines: 3174; unmapped: 0 (0.000%)
- Reverts found: 18; formats: {'Revert "…"': 18}
- Introduce-to-fix delay (days), 753 pairs: p50 70.6, p75 197.3, p90 686.5
- Share of pairs within 90 / 180 / 365 days: 0.534 / 0.730 / 0.819

## Positives by window (rows only; spec minimums 30 train / 10 validation)

|   W |   labelled_rows |   positives |   prod_train_pos |   prod_val_pos |   eval_train_rows |   eval_train_pos |   eval_val_pos |   eval_test_rows |   eval_test_pos |   rows_lost_to_gap |
|----:|----------------:|------------:|-----------------:|---------------:|------------------:|-----------------:|---------------:|-----------------:|----------------:|-------------------:|
|  90 |            2616 |         320 |              274 |             46 |              1550 |              238 |             24 |              523 |              46 |                155 |
| 180 |            2610 |         408 |              350 |             58 |              1511 |              305 |             24 |              521 |              58 |                200 |
| 365 |            2595 |         444 |              381 |             63 |              1216 |              285 |             43 |              518 |              63 |                557 |

## V-19
- git-common-dir from the bare repository: /home/claude/data/express.git
- git-common-dir from a worktree: /home/claude/data/express.git
- Same: True

## Timings (seconds)

|                 |   seconds |
|:----------------|----------:|
| clone           |       0   |
| units           |       1.2 |
| row_filter      |      25.5 |
| label_unlimited |      11.1 |
| label_W90       |      10.9 |
| label_W180      |      11.2 |
| label_W365      |      11.8 |
