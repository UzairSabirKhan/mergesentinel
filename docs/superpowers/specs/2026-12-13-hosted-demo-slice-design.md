# Hosted demo slice (Plan 04/05 slice for 2026-12-14)

## Intent
Make D-198's hosted FRs demonstrable tomorrow: the demo opens with the governance comment on a real
GitHub PR, then Clerk sign-in, the M4 pull-request list and the M8 policy validator. The CLI part is
already done. Decided by Uzair (2026-12-13): demo-slice fidelity; all D-198 hosted FRs; a Clerk
application and a GitHub OAuth app exist; hosting is undecided, so it runs locally first.

FRs: FR1.1 (sign in with GitHub), FR15.9 (assumed: requests without a valid session are refused and
routed to sign-in), FR2.1 (navigation menu), FR2.2 (repository selector), FR2.3 (search, Ctrl+K),
FR4.1–4.6 (PR list, summary, filters, sort, pages, open report), FR8.1–8.6 (policy validator),
FR12.1–12.5 (analyse opened/reopened/synchronized PRs on the default branch, post one comment and
update it; head vs merge base; acknowledge before analysis and show status; ignore duplicates;
reject bad signatures), FR12.11–12.17 through the core.

## Shape (D-194, D-195)
- `backend/ms-hosted`: one FastAPI app (webhook receiver + dashboard API) and a worker process
  (`ms-hosted worker`), SQLModel tables (D-196), adapters: GitHub REST client, Clerk token client,
  SQL report store. Uses ms-core unchanged; network imports live only here (D-081).
- `frontend/ms-dashboard`: Next.js 16 + Tailwind + `@clerk/nextjs` 7 (`proxy.ts`).

## Flow
1. **Onboard** (a command; FR2.8/FR14.1–14.3 are not in D-198): `ms-hosted onboard owner/repo
   --admin <clerk user> --org <clerk org>` fetches the admin's GitHub token from Clerk, clones per
   D-103, creates a per-repository webhook secret (Fernet-encrypted at rest, D-202) and registers the
   webhook at `/webhooks/github/<repository id>` (D-167); if registration fails it prints the URL and
   secret to add by hand.
2. **Webhook** (FR12.1–12.5): verify HMAC-SHA256 with that repository's secret (else 401, nothing
   stored); ignore PRs whose base is not the default branch; deduplicate on
   (pull_request_id, head_sha, event_type, action) (D-269); record the PR, create a Pending run and
   answer 202 at once.
3. **Worker**: claims a Pending run with a conditional update and a lease (D-206's claim, no queue);
   fetches `refs/pull/<n>/head` into the clone and checks the SHA (D-117); runs ms-core
   `AnalyzeChange` (bundled baseline model; custom rules through `LocalRuleRunner`); checks the run
   is not stale (D-215/D-227); renders the comment (Figure 2.8.1.1) and creates or updates it
   (D-244); stores the report; status Analyzed, or Failed with an "Analysis failed" comment (D-172).
4. **Dashboard API**: Clerk session token as a Bearer header only (D-217), verified offline with the
   PEM key and `azp` checked; every query filtered by the token's organization. Routes:
   repositories, pull requests (filters, sort, pages), report, search, policy validation (the
   core's `PolicySet` checks, FR8.2/FR16.6; nothing written, FR8.6).
5. **Dashboard**: M1 sign-in, a layout with every FR2.1 menu entry (screens outside the demo say
   so), repository selector, Ctrl+K search, M4 with a report page, M8 with line numbers, error-line
   highlighting, a summary by error type and Clear.

## Deviations from Chapter 3, recorded for the demo
- No Celery/Redis queues: one worker process polls PostgreSQL (D-206 claim + lease kept; D-217's two
  queues and the sweeper are not built).
- Custom rules run through `LocalRuleRunner` inside the worker, not D-225's rule-runner container.
- No hosted training (the CLI covers FR14.4–14.10); the bundled baseline scores hosted PRs.
- Onboarding is a command, not the M2 dialog. No Caddy; a tunnel or a server is the user's choice.
- SQLite for tests and as a local fallback; PostgreSQL by `DATABASE_URL`.
- No Gemini summary (deferred by D-198); no invitations, roles beyond the token's organization, M5's
  full layout, or audit records.

## Testing
pytest for ms-hosted against SQLite and a fake GitHub/Clerk: signature, base-branch filter,
deduplication, 202 + Pending, worker end to end on a local git repository (comment created, then
updated), stale run, failure comment, API auth (test RSA key, `azp`, organization scoping),
filters/sort/pages, policy validation. Dashboard: `next build` and type check. Not testable here:
live Clerk sign-in, real webhook delivery, Docker; a written end-to-end checklist covers them.

## Implementation notes (2026-12-13, recorded during the build)
- The admin's GitHub token reaches git through `GIT_CONFIG_*` environment variables: never on the
  command line, never written to the clone's config; git errors are redacted before storage.
- The worker treats a run whose lease ran out three times as Failed (no endless retry); any
  analysis exception sets Failed and posts the notice (E9).
- Comment cells built from PR content are code spans with `|` escaped, so paths cannot break the
  table or mention users. Reviewer suggestions are omitted (deferred, as in the CLI); the summary
  line says the AI summary is not part of this release.
- The dashboard fetches the API from server components and server actions with the session token
  from `auth().getToken()`; the browser never calls the API. To confirm live: that token carries
  `azp` (the API refuses tokens without it).
- Pull-request lists are filtered, sorted and paged in Python, not SQL (demo scale).
- Another tenant's repository or PR answers 404, not 403.
- FR15.9 assumed to mean "requests without a valid session are refused and sent to sign-in";
  not found verbatim in the project documents.
- FR13.1–13.4 (decided by Uzair 2026-12-13, option A): a merged PR queues one MergeJob per
  repository (later merges join a waiting job); the worker, after any waiting analyses, fetches
  the default branch and re-runs TrainModel, whose replay records only unrecorded merges and
  recomputes CDI, degradation and erosion. Costs a full replay per merge and may switch the
  model. Replace with D-248's incremental RecordMerge.execute(tip) after the demo.
- Custom-rule isolation (decided 2026-12-13): the report uses D-216/D-225's wording; the D-225
  rule-runner container is built after the demo, together with the Compose deployment.
