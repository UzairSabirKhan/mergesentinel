# axios mining pilot

Repository: https://github.com/axios/axios @ 26fd9fd43a0c8690341a4254abcd60649c27e9c2 (snapshot 2026-12-08T18:54:22+00:00), D-103 clone.

## History
- First-parent units: 1980; by kind: {'squash': 1327, 'single': 490, 'merge': 163}
- Training rows (non-bot, touching supported files): 1076
- Single-parent share (squash + single): 0.918

## Labelling (no window limit)
- Bug-fix units: 561 (hand-check sample: fix_sample.csv, 30 lines)
- Blamed lines: 26338; unmapped: 0 (0.000%)
- Reverts found: 15; formats: {'Revert "…"': 10, 'other': 5}
- Introduce-to-fix delay (days), 1635 pairs: p50 630.9, p75 1497.2, p90 3050.2
- Share of pairs within 90 / 180 / 365 days: 0.224 / 0.325 / 0.418

## Positives by window (rows only; spec minimums 30 train / 10 validation)

|   W |   labelled_rows |   positives |   prod_train_pos |   prod_val_pos |   eval_train_rows |   eval_train_pos |   eval_val_pos |   eval_test_rows |   eval_test_pos |   rows_lost_to_gap |
|----:|----------------:|------------:|-----------------:|---------------:|------------------:|-----------------:|---------------:|-----------------:|----------------:|-------------------:|
|  90 |            1033 |         221 |              128 |             93 |               643 |              101 |             25 |              206 |              93 |                 23 |
| 180 |             992 |         271 |              164 |            107 |               612 |              122 |             35 |              198 |             107 |                 29 |
| 365 |             850 |         235 |              171 |             64 |               388 |               95 |             21 |              169 |              64 |                195 |

## V-19
- git-common-dir from the bare repository: /home/claude/data/axios.git
- git-common-dir from a worktree: /home/claude/data/axios.git
- Same: True

## Timings (seconds)

|                 |   seconds |
|:----------------|----------:|
| clone           |       3   |
| units           |       0.6 |
| row_filter      |      12.6 |
| label_unlimited |      79.6 |
| label_W90       |      78.2 |
| label_W180      |      79.3 |
| label_W365      |      77.4 |
