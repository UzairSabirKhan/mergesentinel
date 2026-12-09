# httpx mining pilot

Repository: https://github.com/encode/httpx @ e347fb5e93b91f7cf63a575f595f33db8d90fe20 (snapshot 2026-11-26T15:49:11+00:00), D-103 clone.

## History
- First-parent units: 1421; by kind: {'squash': 1240, 'single': 145, 'merge': 36}
- Training rows (non-bot, touching supported files): 914
- Single-parent share (squash + single): 0.975

## Labelling (no window limit)
- Bug-fix units: 131 (hand-check sample: fix_sample.csv, 30 lines)
- Blamed lines: 409; unmapped: 0 (0.000%)
- Reverts found: 3; formats: {'Revert "…"': 3}
- Introduce-to-fix delay (days), 180 pairs: p50 151.4, p75 391.5, p90 670.4
- Share of pairs within 90 / 180 / 365 days: 0.372 / 0.517 / 0.728

## Positives by window (rows only; spec minimums 30 train / 10 validation)

|   W |   labelled_rows |   positives |   prod_train_pos |   prod_val_pos |   eval_train_rows |   eval_train_pos |   eval_val_pos |   eval_test_rows |   eval_test_pos |   rows_lost_to_gap |
|----:|----------------:|------------:|-----------------:|---------------:|------------------:|-----------------:|---------------:|-----------------:|----------------:|-------------------:|
|  90 |             912 |          63 |               58 |              5 |               566 |               49 |              9 |              182 |               5 |                 22 |
| 180 |             912 |          79 |               72 |              7 |               559 |               61 |             10 |              182 |               7 |                 31 |
| 365 |             910 |         106 |               98 |              8 |               504 |               68 |             18 |              181 |               8 |                 99 |

## V-19
- git-common-dir from the bare repository: /home/claude/data/httpx.git
- git-common-dir from a worktree: /home/claude/data/httpx.git
- Same: True

## Timings (seconds)

|                 |   seconds |
|:----------------|----------:|
| clone           |       0   |
| units           |       0.1 |
| row_filter      |       8.5 |
| label_unlimited |       5.9 |
| label_W90       |       5.1 |
| label_W180      |       5.7 |
| label_W365      |       5.8 |
