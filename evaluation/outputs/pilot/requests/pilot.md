# requests mining pilot

Repository: https://github.com/psf/requests @ 76dfda3dbbe33933fa68700320ad889a3b97aa6a (snapshot 2026-12-03T22:56:05+00:00), D-103 clone.

## History
- First-parent units: 2671; by kind: {'single': 1354, 'merge': 1104, 'squash': 213}
- Training rows (non-bot, touching supported files): 1416
- Single-parent share (squash + single): 0.587

## Labelling (no window limit)
- Bug-fix units: 312 (hand-check sample: fix_sample.csv, 30 lines)
- Blamed lines: 935; unmapped: 0 (0.000%)
- Reverts found: 30; formats: {'Revert "…"': 30}
- Introduce-to-fix delay (days), 337 pairs: p50 162.8, p75 781.1, p90 2024.1
- Share of pairs within 90 / 180 / 365 days: 0.371 / 0.507 / 0.656

## Positives by window (rows only; spec minimums 30 train / 10 validation)

|   W |   labelled_rows |   positives |   prod_train_pos |   prod_val_pos |   eval_train_rows |   eval_train_pos |   eval_val_pos |   eval_test_rows |   eval_test_pos |   rows_lost_to_gap |
|----:|----------------:|------------:|-----------------:|---------------:|------------------:|-----------------:|---------------:|-----------------:|----------------:|-------------------:|
|  90 |            1416 |         123 |              118 |              5 |               856 |               92 |             20 |              283 |               5 |                 63 |
| 180 |            1413 |         154 |              147 |              7 |               836 |              115 |             23 |              282 |               7 |                 85 |
| 365 |            1371 |         187 |              173 |             14 |               782 |              135 |             20 |              274 |              14 |                119 |

## V-19
- git-common-dir from the bare repository: /home/claude/data/requests.git
- git-common-dir from a worktree: /home/claude/data/requests.git
- Same: True

## Timings (seconds)

|                 |   seconds |
|:----------------|----------:|
| clone           |       0   |
| units           |       3.8 |
| row_filter      |      18   |
| label_unlimited |       9.8 |
| label_W90       |       8.9 |
| label_W180      |       8.3 |
| label_W365      |       8.4 |
