# requests mining pilot

Repository: https://github.com/psf/requests @ 76dfda3dbbe33933fa68700320ad889a3b97aa6a (snapshot 2026-12-03T22:56:05+00:00), D-103 clone.

## History
- First-parent units: 2671; by kind: {'single': 1354, 'merge': 1104, 'squash': 213}
- Training rows (non-bot, touching supported files): 1416
- Single-parent share (squash + single): 0.587

## Labelling (no window limit)
- Bug-fix units: 319 (hand-check sample: fix_sample.csv, 30 lines)
- Blamed lines: 5094; unmapped: 0 (0.000%)
- Reverts found: 30; formats: {'Revert "…"': 30}
- Introduce-to-fix delay (days), 371 pairs: p50 199.8, p75 763.2, p90 2049.4
- Share of pairs within 90 / 180 / 365 days: 0.358 / 0.493 / 0.644

## Positives by window (rows only; spec minimums 30 train / 10 validation)

|   W |   labelled_rows |   positives |   prod_train_pos |   prod_val_pos |   eval_train_rows |   eval_train_pos |   eval_val_pos |   eval_test_rows |   eval_test_pos |   rows_lost_to_gap |
|----:|----------------:|------------:|-----------------:|---------------:|------------------:|-----------------:|---------------:|-----------------:|----------------:|-------------------:|
|  90 |            1416 |         130 |              122 |              8 |               856 |               96 |             20 |              283 |               8 |                 63 |
| 180 |            1413 |         164 |              154 |             10 |               836 |              122 |             23 |              282 |              10 |                 85 |
| 365 |            1371 |         201 |              184 |             17 |               782 |              145 |             21 |              274 |              17 |                119 |

## V-19
- git-common-dir from the bare repository: /home/claude/data/requests.git
- git-common-dir from a worktree: /home/claude/data/requests.git
- Same: True

## Timings (seconds)

|                 |   seconds |
|:----------------|----------:|
| clone           |       0   |
| units           |       3.4 |
| row_filter      |      17.2 |
| label_unlimited |      15.1 |
| label_W90       |      11.6 |
| label_W180      |      13.4 |
| label_W365      |      13.5 |
