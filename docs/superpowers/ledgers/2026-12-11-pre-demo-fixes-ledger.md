# Ledger: pre-demo fixes (2026-12-11)

Design: `docs/superpowers/specs/2026-12-11-pre-demo-fixes-design.md`. Branch `feat/plan-03-analysis-cli`,
commits c648bc4..HEAD on top of 3f13dc1. Uzair's decisions: sudden rule = size-adjusted CDI + top 2.5%;
custom rules = restore Spec 01 §7 / CON-18 with CLI opt-in; `.js` → `.ts` yes; pre-demo fixes yes.

## Work
- CI: `make venv` installs evaluation requirements. Reproduced in a venv built exactly as CI does
  (`ModuleNotFoundError: pandas`), green after; full suite green in that venv.
- Bot merges measured on analysed files only — test_bot_merge_measured_on_analysed_files_only RED→GREEN.
- NodeNext `.js` → `.ts`/`.tsx`, `import x = require()` — test_js_specifier_resolves_to_ts_source,
  test_ts_import_equals_require RED→GREEN.
- Custom rules: RuleBase contract, allow-list, banned names, `-I` without `-S`, CLI opt-in —
  test_custom contract tests, test_rules_api, runner tests, test_analyze_runs_custom_rules_only_when_asked RED→GREEN.
- Degradation: lines changed per merge, size-adjusted CDI, 97.5th-percentile sudden rule, shared-timestamp
  fix — test_degradation additions, test_lines_changed_recorded_for_analysed_files, test_lines_changed_round_trip RED→GREEN.
- README, `scripts/build_wheelhouse.sh`, `ethernet_test.sh` (retrain; step 6 must run a rule).

## Rulings
- Ruling: graphs go to the rule in an input folder (Chapter 3), not on stdin (Spec 01 §7) — Chapter 3 outranks
  Spec 01 in the authority order — cost if wrong: none for behaviour; Spec 01 §7 text is stale.
- Ruling: `not_run` added to RuleResult statuses for the CLI without `--run-custom-rules` — the opt-in needs a
  reportable state — cost if wrong: hosted (Plan 04) never produces it.
- Ruling: each allowed module exposes a hard-coded list of names — re-exports (fnmatch.os) make "any public
  name" unsafe — cost if wrong: a legitimate name missing from a list is rejected with a clear message.
- Ruling: the gradual rule (±2 scaled MAD of past window means) runs on the size-adjusted CDI — one series for
  all degradation statistics — cost if wrong: gradual states differ from the raw-CDI version.
- Ruling: the quality category's CDI band still uses the raw CDI of measured merges — Uzair's choice named the
  degradation check only — cost if wrong: a large but size-typical change can still rate Medium.
- Ruling: an exact `.js` file wins over a `.ts` source of the same name — keeps the old resolution order —
  cost if wrong: differs from TypeScript, which prefers the `.ts`.
- Ruling: lines changed counts a rename under its new path and binary files as 0 — git numstat semantics —
  cost if wrong: none measurable.
- Ruling: CLI results schema becomes "2"; an old results.db must be deleted (message says so) — pre-release
  data — cost if wrong: one retrain per user.
- Ruling: the bundled baseline was not rebuilt after the resolver change — its training repositories are
  JavaScript with real `.js` files, so the fallback does not fire there — cost if wrong: not verified
  byte-identical; rebuild before the final evaluation.

## Review (fresh reviewer, opus) — verdict "with fixes"
- Final: fixed #1 allow-list bypasses (`from fnmatch import os`, `fnmatch.os.system`, `re.enum.sys`, match
  patterns on private attributes, module passed as a value) — test_modules_expose_only_their_own_api,
  test_match_patterns_cannot_reach_private_attributes RED→GREEN.
- Final: fixed #2 merge inside its own size fit below 200 measured merges — test_merge_is_never_inside_its_own_size_fit,
  test_size_adjusted_history_matches_single_states_once_the_fit_is_fixed RED→GREEN.
- Final: fixed #3 rehearsal never ran a rule — step 6 now fails without a completed rule; re-rehearsed with one.
- Final: suite 379 core + 69 CLI + 12 evaluation passed; lint clean.
- Final: minor (deferred): #4 np.quantile interpolates, so the sudden rate is above 2.5% early in history
  (reviewer: 4.5% for merges 30–60); `method="higher"` would fix it.
- Final: minor (deferred): #5 degradation_state(own_merge=True) and degradation_states disagree when measured
  merges share a timestamp; production does not call the former that way.
- Final: minor (deferred): #6 an indirect RuleBase subclass passes the ast check but fails at run time;
  `RuleBase as RB` gets a misleading message.
- Final: minor (deferred): #7 without --run-custom-rules, "Exit status: 0 (no new violations)" does not say
  rules were skipped.
- Final: minor (deferred): #9 `export import x = require()` is not extracted (grammar limitation).
- Final: minor (deferred): #10 str.format can read private attributes (text only).
- #8 (design note said .mjs/.cjs map to .ts) corrected in the note.

## Measurements
- Offline rehearsal from the wheelhouse under unshare -rn (httpx copy with a policy and a rule): install,
  policy check, retrain, analyze, analyze --run-custom-rules all exit 0; NO_TRANSPORT_TO_MODELS completed.
  Log: `2026-12-11-offline-rehearsal.log`. Wheelhouse: 21 wheels (`2026-12-11-wheelhouse-linux-manifest.txt`).
- Express retrain on the same machine: old code (3f13dc1) 201 s, new code 216 s (PER-9 limit 20 min).
  finish() alone on 3,916 express merges: 1.0 s.
- Stored states under the final code (finish() re-run on the recorded merges):

| Repo | Merges | Measured | Sudden (of measured, ≥30 history) | Gradually degrading | Improving | Stable | Too little history |
|---|---|---|---|---|---|---|---|
| httpx | 1421 | 639 | 6 (1.0%) | 4.3% | 4.2% | 87.3% | 3.9% |
| flask | 2283 | 702 | 19 (2.8%) | 10.2% | 19.0% | 63.9% | 6.1% |
| requests | 2671 | 789 | 19 (2.5%) | 8.9% | 15.0% | 72.4% | 2.9% |
| express | 3916 | 1600 | 75 (4.8%) | 18.9% | 13.0% | 65.0% | 1.2% |
| axios | 1980 | 645 | 22 (3.6%) | 8.4% | 2.7% | 83.1% | 4.6% |

## Open for Uzair
- D-rows to add: size-adjusted CDI + percentile sudden rule (amends D-114's median/MAD for sudden events);
  ±2 MAD gradual band; unchanged merges outside the statistics; per-merge sudden; CLI custom-rule opt-in
  (FR16 default); per-module rule API; `.js` → `.ts` resolution (extends D-097).
- Chapter 3: CLI tables (lines_changed, raw_deltas, reference_merges, nullable CDI/risk columns; schema "2");
  feature_schema_version as text; degradation decision table; custom-rule contract text (RuleBase, allow-list, opt-in).
- Gradual/improving states still reach 13–19% on flask and express.
