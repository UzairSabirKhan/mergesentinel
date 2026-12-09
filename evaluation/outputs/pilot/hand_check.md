# Hand-checked bug-fix precision: httpx (D-101)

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
- 30 units from one repository. httpx is not a baseline training repository, so the precision
  of the baseline's labels (flask, requests, express, axios) is not measured. Their
  `fix_sample.csv` files are unchecked.
- Row-level marks were reviewed in conversation and are not stored here; only the totals are.
