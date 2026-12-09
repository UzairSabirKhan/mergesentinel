# Hand-checked bug-fix precision (D-101)

## httpx

Sample: `fix_sample.csv` (30 bug-fix units, `random.Random(42)`), unchanged by the final-review
fixes. Marked by Uzair; reviewed against each unit's diff; criterion confirmed 2026-12-09.

**Criterion (strict):** a unit is a real fix only if it corrects faulty behaviour in code.
Changes to docs, CI, dependencies, or pure renames are not fixes, even when their message says "fix".

| Measure | Real fixes | Share | Wilson 95% interval |
|---|---|---|---|
| All sampled bug-fix units | 14 / 30 | 46.7% | 30.2%–63.9% |
| Units that touch analysed code | 14 / 20 | 70.0% | 48.1%–85.5% |

The second row is the one that matters for labels. A "fix" that touches no analysed file blames
no line, so it cannot produce a positive (D-100). The first row measures the keyword rule alone.

Limits:
- 30 units from one repository. httpx is not a baseline training repository.
- Row-level marks were reviewed in conversation and are not stored here; only the totals are.

## express (baseline training repository), 2026-12-10

Sample: `express/fix_sample.csv` as regenerated after the final-review fixes (30 units). Marked
by Uzair, then reviewed against each diff. Row-level marks, review and reason are in
`express/hand_check.csv`. Same strict criterion. "Borderline" rows count as not fixes under the
strict reading and as fixes under the lenient one. There are five: examples adapted to an API
change, test-infrastructure fixes, and one enhancement-like change.

| Measure | Strict | Lenient |
|---|---|---|
| All sampled bug-fix units | 13 / 30 = 43.3% (27.4%–60.8%) | 18 / 30 = 60.0% (42.3%–75.4%) |
| Units that touch analysed code | 13 / 25 = 52.0% (33.5%–70.0%) | — |
| Units that delete analysed lines (the only ones that can produce labels) | 12 / 22 = 54.5% (34.7%–73.1%) | 17 / 22 = 77.3% (56.6%–89.9%) |

Intervals are Wilson 95%. On the 25 non-borderline rows the review agreed with Uzair's marks on
18. The 7 disagreements run both ways: two rows marked "no" are real code bugs (`f93af823dff0`,
`e606d99dc892`), and five marked "yes" are dependency, style, comment or test-only changes.

Findings:
- About half of the fixes that can produce labels in express are not bug fixes under the strict
  reading. The training labels carry substantial noise (LI-7), which caps what any feature set
  can reach.
- The commonest false fixes in code: examples adapted to an API change, style-only edits, test
  infrastructure, and the keyword "error" matching API names (`app.error()`) or added tests.
- Two real fixes add lines only (`68290ee87af9` among them). Line-level SZZ cannot blame them, a
  known limitation.
