# axios mining pilot

Repository: https://github.com/axios/axios @ 26fd9fd43a0c8690341a4254abcd60649c27e9c2 (snapshot 2026-12-08T18:54:22+00:00), D-103 clone.

## History
- First-parent units: 1980; by kind: {'squash': 1327, 'single': 490, 'merge': 163}
- Training rows (non-bot, touching supported files): 1030
- Single-parent share (squash + single): 0.918

## Labelling (no window limit)
- Bug-fix units: 560 (hand-check sample: fix_sample.csv, 30 lines)
- Blamed lines: 10933; unmapped: 0 (0.000%)
- Reverts found: 15; formats: {'Revert "…"': 10, 'other': 5}
- Introduce-to-fix delay (days), 1592 pairs: p50 636.8, p75 1497.1, p90 3097.0
- Share of pairs within 90 / 180 / 365 days: 0.217 / 0.320 / 0.413

## Positives by window (rows only; spec minimums 30 train / 10 validation)

|   W |   labelled_rows |   positives |   prod_train_pos |   prod_val_pos |   eval_train_rows |   eval_train_pos |   eval_val_pos |   eval_test_rows |   eval_test_pos |   rows_lost_to_gap |
|----:|----------------:|------------:|-----------------:|---------------:|------------------:|-----------------:|---------------:|-----------------:|----------------:|-------------------:|
|  90 |             987 |         212 |              120 |             92 |               610 |               95 |             22 |              197 |              92 |                 27 |
| 180 |             946 |         263 |              156 |            107 |               582 |              120 |             30 |              189 |             107 |                 29 |
| 365 |             804 |         225 |              161 |             64 |               368 |               94 |             23 |              160 |              64 |                183 |

## V-19
- git-common-dir from the bare repository: /home/claude/data/axios.git
- git-common-dir from a worktree: /home/claude/data/axios.git
- Same: True

## Timings (seconds)

|                 |   seconds |
|:----------------|----------:|
| clone           |       0   |
| units           |       0.6 |
| row_filter      |      13.4 |
| label_unlimited |      70.2 |
| label_W90       |      70.8 |
| label_W180      |      69.5 |
| label_W365      |      67.7 |
