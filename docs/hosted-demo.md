# Hosted demo slice — run book

What runs: `ms-hosted serve` (webhook receiver + dashboard API), `ms-hosted worker` (analysis),
`frontend/ms-dashboard` (Next.js). Design: `docs/superpowers/specs/2026-12-13-hosted-demo-slice-design.md`.

Not verified in the build workspace (no Clerk account, no public URL, no Docker there): live
Clerk sign-in, real webhook delivery from GitHub, the tunnel. The checklist at the end covers them.

## 1. Accounts (once)

**GitHub OAuth app** (github.com → Settings → Developer settings → OAuth Apps → New):
- Homepage URL: `http://localhost:3000`
- Authorization callback URL: the one Clerk shows when you enable custom credentials (below).
- Keep the client ID and secret for Clerk. Do not put them in this repository.

**Clerk application** (dashboard.clerk.com):
1. Create an application with GitHub as a sign-in method.
2. GitHub connection → *Use custom credentials* → paste the OAuth app's client ID and secret.
   Clerk's shared development credentials do not return a usable GitHub token to the backend API,
   so custom credentials are required for onboarding and comments.
3. Scopes on that connection: `repo` and `admin:repo_hook` (clone, comment, register the webhook).
   For a public repository `public_repo` can replace `repo`. Check the scope field in the Clerk
   dashboard; its location has moved between Clerk versions.
4. Enable Organizations and create one (the tenant; D-217). Note its id (`org_...`) and your user id
   (`user_...`) from the Clerk dashboard.
5. API keys: publishable key, secret key, and the **PEM public key** (used for networkless token
   verification).

## 2. Environment

Generate the Fernet key **once** and paste the literal value below: every process (onboard,
serve, worker) must use the same key, or the webhook secrets cannot be decrypted and every
delivery answers 500 with "MS_FERNET_KEY differs from onboarding".

```bash
.venv/bin/ms-hosted new-key        # copy the printed value into MS_FERNET_KEY below
```

API and worker (a git-ignored `.env` you source in each terminal — never commit it):

```bash
export DATABASE_URL=sqlite:///./ms-hosted.db      # or postgresql+psycopg://... (driver not bundled)
export MS_DATA_DIR=$PWD/ms-hosted-data            # clones and history (stored as absolute paths)
export MS_FERNET_KEY=<the value printed once>   # same in every terminal
export PUBLIC_URL=https://<your-tunnel-host>       # where GitHub reaches /webhooks/github/...
export DASHBOARD_ORIGINS=http://localhost:3000     # the azp check: open the dashboard at exactly this origin, not 127.0.0.1
export CLERK_SECRET_KEY=sk_test_...
export CLERK_JWT_KEY="$(cat clerk-public.pem)"     # or the PEM with \n escapes
```

Dashboard: copy `frontend/ms-dashboard/.env.example` to `.env.local` and fill it in
(`MS_API_URL=http://127.0.0.1:8000`).

## 3. Run locally

```bash
make venv                                  # once
.venv/bin/ms-hosted serve --port 8000      # terminal 1
.venv/bin/ms-hosted worker                 # terminal 2 (one worker only in this slice)
cd frontend/ms-dashboard && npm ci && npm run dev   # terminal 3 → http://localhost:3000
```

Expose port 8000 with a tunnel of your choice (for example `cloudflared tunnel --url
http://localhost:8000` or `ngrok http 8000`) and set `PUBLIC_URL` to its HTTPS address before
onboarding: the webhook is registered with that URL.

## 4. Demo repository

1. Fork `encode/httpx` into your account (the admin needs admin rights to add the webhook).
2. On the fork's default branch (`master`) commit the kit: copy `demo/httpx/ms-config.yaml`,
   `demo/httpx/policies/` and `demo/httpx/rules/` to the repository root.
3. Onboard (clones, records history with TrainModel, registers the webhook):
   ```bash
   .venv/bin/ms-hosted onboard <you>/httpx --admin user_... --tenant org_...
   ```
   If it prints *"The webhook could not be registered"*, add it by hand with the printed payload URL
   and secret (content type `application/json`, event *Pull requests*).
4. Open a PR against `master` with `demo/httpx/demo-change.patch` applied
   (`git apply demo/httpx/demo-change.patch`). Expected findings: see
   `demo/httpx/expected-analyze.txt` (the CLI and the worker use the same core).

If the dashboard shows "The API refused this session", the API's `CLERK_JWT_KEY` is missing or
wrong, or the browser origin is not in `DASHBOARD_ORIGINS`. Stopping the worker with Ctrl+C
hands its current run back; set `MS_LEASE_SECONDS` lower than 600 if a killed worker should be
recovered sooner.

## 5. End-to-end checklist

- [ ] `http://localhost:3000` without a session redirects to sign-in; GitHub sign-in works.
- [ ] After sign-in, with the organization active, Repositories lists the fork.
- [ ] GitHub → fork → Settings → Webhooks shows the hook; *Recent deliveries* shows `ping` → 200.
- [ ] Opening the PR: delivery answered 202 at once; the PR appears on Pull Requests as Pending.
- [ ] Within a minute: status Analyzed; one MergeSentinel comment on the PR in Figure 2.8.1.1 order,
      with the three violations of `expected-analyze.txt` and a *Full report* link.
- [ ] Push another commit: the same comment is updated, not a second one.
- [ ] Redeliver the same delivery from GitHub: answered `duplicate`, no new run.
- [ ] Merge the PR on GitHub: the delivery answers `merged`; within about 2 minutes the worker log
      shows `Merges recorded: 1 new, N in history`, the degradation state and erosion per layer
      pair (FR13.1–13.4). The PR's report does not change (FR13.10).
- [ ] Filters, sort and pages on Pull Requests; Ctrl+K finds the PR by title or number.
- [ ] Policy Validator: a valid draft passes; a draft with `deny api -> nowhere` fails with the line
      highlighted; Clear empties both; the repository is unchanged.
- [ ] Switch to another organization (or none): the repository and PR are not visible.

## Known limits of this slice (recorded in the design note)

One worker; a merge re-runs the history replay (about 2 minutes on httpx, and it may retrain the
model) instead of D-248's incremental recorder; custom rules run in the worker process (not sandboxed — only rules committed on the
default branch run); the bundled baseline scores PRs; no re-analyse button, invitations, roles,
audit records, AI summary or removal; lists are filtered in the API process (demo scale).
