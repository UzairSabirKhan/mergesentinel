# MergeSentinel end-to-end tests (Playwright)

Playwright Test (JavaScript) suite for the MergeSentinel dashboard and API. Every run starts the
API and the dashboard on a freshly seeded database, so results do not depend on demo data.

## Run locally (Ubuntu or WSL2)

1. Stop any running `ms-hosted serve` and `npm run dev`. The suite starts its own servers on ports
   8000 and 3000, and refuses to run if those ports are busy.
2. Once: `make venv` at the repository root, `npm ci` here and in `frontend/ms-dashboard`, then
   `npx playwright install --with-deps`.
3. Copy `.env.e2e.example` to `.env.e2e`, fill it in (LF line endings), and load it:
   `set -a; source .env.e2e; set +a`.
4. Run:

| Command | What runs |
| --- | --- |
| `npm run test:chromium` | API tests and every browser test on Chromium |
| `npm run test:smoke` | only `@smoke` |
| `npm run test:all-browsers` | Chromium, Firefox and Microsoft Edge, without visual tests (Edge needs `npx playwright install msedge` once; it asks for sudo) |
| `npm run test:all-browsers:prod` | the same, against a production build of the dashboard (`next build` first, about a minute); use it for cross-browser results |
| `npm run test:codegen-raw` | the raw codegen recording (lab evidence; excluded from every other run) |
| `npm run test:visual` | visual baselines (add `-- --update-snapshots` once, then review the images) |
| `npm run report` | open the last HTML report |

## How a run works

1. The API web server command runs `seed/seed.py`. It deletes `.e2e-data/`, writes
   `test-data/seed.json` into a new SQLite database, and creates a bare git repository with the
   policy files.
2. `ms-hosted serve` starts on that database, and the dashboard starts with `MS_API_URL` pointing at
   it.
3. The `setup` project signs the test user in with `@clerk/testing`, makes `E2E_ORG_ID` the active
   organization, and saves the session to `playwright/.auth/user.json`.
4. Every other project starts from that session.

## Layout

| Path | Contents |
| --- | --- |
| `pages/` | Page objects: `SignInPage`, `RepositoriesPage`, `PullRequestsPage`, `ReportPage`, `PolicyValidatorPage`, plus `TopBar` and `SideMenu` (shared by `BasePage`) |
| `fixtures/index.js` | Custom fixtures: page objects, seed data, `httpxPulls`, `apiToken`, `api`, `anonymousApi` |
| `test-data/` | Seed data and data-driven inputs (filters, validator drafts, search terms, viewports) |
| `tests/ui/` | Auth, repositories, pull requests, report, validator, navigation, search |
| `tests/api/` | Dashboard API (GET, POST), webhook, PUT/PATCH/DELETE refused with 405 |
| `tests/network/` | Interception of the browser's Server Action requests |
| `tests/visual/`, `tests/responsive/` | Screenshot comparison; desktop widths of 1,280 px and wider (UI-3) |
| `tests/tools/` | Codegen recording (raw and reviewed), deliberate evidence capture |
| `tests/ai/` | Seed test for the Playwright agents; agent output goes in `tests/ai/generated/` |

**Tags:** `@smoke`, `@regression`, `@negative`, `@api`, `@network`, `@visual`, `@responsive`,
`@evidence`, `@defect`.

## CI

`.github/workflows/e2e.yml` runs the API and Chromium projects without `@visual`. It needs five
repository secrets, under Settings → Secrets and variables → Actions:

- `CLERK_PUBLISHABLE_KEY`
- `CLERK_SECRET_KEY`
- `CLERK_JWT_KEY` (the PEM text)
- `E2E_CLERK_USER_EMAIL`
- `E2E_ORG_ID`

The HTML report is uploaded as an artifact.

## AI-assisted testing

**Playwright MCP.** In an MCP client (for example VS Code with GitHub Copilot, or Claude Code), add:

```json
{ "mcpServers": { "playwright": { "command": "npx", "args": ["@playwright/mcp@latest"] } } }
```

Start the servers first, with `npx playwright test tests/ai --project=chromium --headed` or your
own run. Then let the assistant explore `http://localhost:3000`. It must sign in as the test user,
because the dashboard requires a session.

**Test agents (planner, generator, healer).** Playwright 1.66 offers
`npx playwright init-agents --loop=<claude|codex|copilot|opencode|vscode|vscode-legacy>`. Run it with
`--project=chromium`. The seed test is `tests/ai/seed.spec.js`.

Example prompts:

- **Planner:** "Using tests/ai/seed.spec.js, explore the Pull Requests page and its filters. Write
  a Markdown plan of five tests, including an empty result and the page boundary at 20 rows."
- **Generator:** "Implement the approved plan as Playwright tests in tests/ai/generated/, using the
  page objects in pages/ and the fixtures in fixtures/index.js."
- **Healer:** break one locator in a generated test on purpose. Ask the healer to fix it from the
  trace without weakening the assertion.
