# Hosted demo slice — implementation plan

> Spec: `docs/superpowers/specs/2026-12-13-hosted-demo-slice-design.md` (approved 2026-12-13).
> Executed natively, test-first (Uzair's standing instruction). Packages: `backend/ms-hosted`
> (network allowed), `frontend/ms-dashboard`. ms-core and ms-cli are not changed except to import.

## Global constraints
- Python 3.14; FastAPI 0.168.0, uvicorn 0.56.0, SQLModel (pinned exact, D-196), httpx, PyJWT
  (RS256 via `cryptography`), cryptography (Fernet, D-202). Next.js 16.5.1, @clerk/nextjs 7.15.0.
- The no-network-imports guard keeps covering ms-core and ms-cli only.
- Secrets only from environment variables; `.env` files git-ignored; tokens never logged or stored.
- Commit identity and trailers as in the repository's earlier commits.

## Builder calls (recorded deviations, beyond the spec's list)
- Hosted history and models reuse ms-cli's `SqliteResultStore`/`ModelFileStore`, one SQLite file
  per repository clone (Chapter 3's PostgreSQL tables for CDI history are not built). Onboarding
  runs `TrainModel` once so CDI, quality and history exist (D-263).
- The app's own tables (repositories, pr_events, pull_requests, analysis_runs, reports) use SQLModel.
- Tenant = the token's active organization, or the user when no organization is active.

## Tasks
1. **Package, settings, tables, secrets** — `ms_hosted.settings`, `ms_hosted.db` (SQLModel tables,
   `create_all`), `ms_hosted.secrets` (Fernet). Tests: tables create on SQLite; Fernet round trip.
2. **Webhook receiver** (FR12.1–12.5) — `POST /webhooks/github/{repository_id}`. Tests: bad or
   missing signature → 401 and nothing stored; ping → 200; base not default → 202 ignored;
   opened → 202 + Pending run; same delivery again → no new run; unknown action ignored.
3. **GitHub and Clerk clients** — `GitHubClient` (comment create/update/find, webhook register,
   PR fetch), `ClerkClient.github_token(user_id)`. Tests with `httpx.MockTransport`.
4. **Onboard command** — `ms-hosted onboard owner/repo --admin --tenant` with an injectable cloner.
   Tests on a local bare repository: row created, secret encrypted, history recorded, webhook
   registration called (fake), failure leaves nothing.
5. **Worker** — claim with lease, fetch PR head, `AnalyzeChange`, render Markdown (Figure
   2.8.1.1), stale check, create-then-update comment, failure comment. Tests on a local repository
   with a fake GitHub: Analyzed + comment created; second run updates the same comment; stale run →
   Superseded and no comment; exception → Failed + "Analysis failed" comment.
6. **Dashboard API** — auth dependency (RS256, exp/nbf, `azp`, tenant), routes: repositories,
   pulls (filters by title/author, risk band, status, quality; sort newest/risk; pages), report,
   search, policy validation. Tests with a test RSA key: 401 without/with a bad token, wrong `azp`,
   tenant isolation, each filter, sort, pagination, validation result shape and FR8.6.
7. **Dashboard** — Next.js app: sign-in (M1), layout with every FR2.1 entry, repository selector,
   Ctrl+K search, M4 list + report page, M8 validator, placeholders for out-of-demo screens.
   Check: `npm run build` and type check pass.
8. **Run book and wiring** — Makefile/CI include ms-hosted tests; `docs/hosted-demo.md` with env
   vars, Clerk/GitHub settings, local run, tunnel, end-to-end checklist; full suite; fresh review.
