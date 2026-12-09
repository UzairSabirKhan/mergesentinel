# flask mining pilot

Repository: https://github.com/pallets/flask @ 49943b5a94413a530761350f04e896f76e8d620e (snapshot 2026-10-30T15:05:20+00:00), D-103 clone.

## History
- First-parent units: 2283; by kind: {'single': 1200, 'merge': 1029, 'squash': 54}
- Training rows (non-bot, touching supported files): 1205
- Single-parent share (squash + single): 0.549

## Labelling (no window limit)
- Bug-fix units: 391 (hand-check sample: fix_sample.csv, 30 lines)
- Blamed lines: 2949; unmapped: 0 (0.000%)
- Reverts found: 3; formats: {'Revert "…"': 3}
- Introduce-to-fix delay (days), 458 pairs: p50 293.9, p75 649.8, p90 1927.3
- Share of pairs within 90 / 180 / 365 days: 0.391 / 0.448 / 0.526

## Positives by window (rows only; spec minimums 30 train / 10 validation)

|   W |   labelled_rows |   positives |   prod_train_pos |   prod_val_pos |   eval_train_rows |   eval_train_pos |   eval_val_pos |   eval_test_rows |   eval_test_pos |   rows_lost_to_gap |
|----:|----------------:|------------:|-----------------:|---------------:|------------------:|-----------------:|---------------:|-----------------:|----------------:|-------------------:|
|  90 |            1193 |         124 |              119 |              5 |               755 |              113 |              6 |              238 |               5 |                 11 |
| 180 |            1190 |         143 |              136 |              7 |               748 |              128 |              8 |              237 |               7 |                 17 |
| 365 |            1172 |         166 |              157 |              9 |               721 |              144 |             12 |              234 |               9 |                 36 |

## V-19
- git-common-dir from the bare repository: /home/claude/data/flask.git
- git-common-dir from a worktree: /home/claude/data/flask.git
- Same: True

## Timings (seconds)

|                 |   seconds |
|:----------------|----------:|
| clone           |       0   |
| units           |       4.3 |
| row_filter      |      17.9 |
| label_unlimited |      13.9 |
| label_W90       |      12.8 |
| label_W180      |      12.8 |
| label_W365      |      12   |
