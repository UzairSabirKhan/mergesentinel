// @ts-check
const path = require("path");
const { defineConfig, devices } = require("@playwright/test");

const DASHBOARD = process.env.DASHBOARD_URL ?? "http://localhost:3000";
const API = process.env.API_URL ?? "http://127.0.0.1:8000";
const CI = !!process.env.CI;
// E2E_PROD=1 runs a local suite against a production build, as CI does: a dev server is slow
// enough under parallel load to fail timing-sensitive tests in Firefox and Edge.
const PROD = CI || !!process.env.E2E_PROD;
const REPO = path.resolve(__dirname, "..");
const DATA_DIR = path.join(__dirname, ".e2e-data");
const PYTHON = path.join(REPO, ".venv", "bin", "python");

for (const name of ["E2E_CLERK_USER_EMAIL", "E2E_ORG_ID", "CLERK_JWT_KEY"]) {
  if (!process.env[name])
    console.warn(`e2e: ${name} is not set (load .env.e2e first)`);
}

const signedIn = {
  dependencies: ["setup"],
  use: { storageState: "playwright/.auth/user.json" },
};
const browserTests =
  /tests[\\/](ui|network|responsive|visual|tools|ai)[\\/].*\.spec\.js/;

module.exports = defineConfig({
  testDir: "./tests",
  // The raw codegen recording is lab evidence, not a regression test: E2E_RAW=1 runs it.
  testIgnore: process.env.E2E_RAW ? [] : ["**/tools/codegen-raw.spec.js"],
  fullyParallel: true,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  workers: CI ? 2 : undefined,
  reporter: [
    ["html", { open: "never" }],
    ["list"],
    ["junit", { outputFile: "results/junit.xml" }],
  ],
  use: {
    baseURL: DASHBOARD,
    locale: "en-US",
    timezoneId: "UTC",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    trace: "retain-on-failure",
  },
  expect: {
    toHaveScreenshot: { maxDiffPixelRatio: 0.01, animations: "disabled" },
  },
  projects: [
    { name: "setup", testMatch: /global\.setup\.js/ },
    // API tests need a browser only to obtain a session token.
    {
      name: "api",
      testMatch: /tests[\\/]api[\\/].*\.spec\.js/,
      ...signedIn,
      use: { ...devices["Desktop Chrome"], ...signedIn.use },
    },
    ...[
      ["chromium", "Desktop Chrome"],
      ["firefox", "Desktop Firefox"],
      // The SRS supports Chrome, Edge and Firefox. WebKit is left out: it drops Clerk's Secure
      // session cookies over http://localhost, so every signed-in test would fail.
      ["msedge", "Desktop Edge", { channel: "msedge" }],
    ].map(([name, device, extra = {}]) => ({
      name,
      testMatch: browserTests,
      ...signedIn,
      use: { ...devices[device], ...extra, ...signedIn.use },
    })),
  ],
  // Both servers start fresh on the seeded data. Stop the demo servers first: a server already
  // on these ports is an error, so tests never run against the demo database by mistake.
  webServer: [
    {
      command: `"${PYTHON}" seed/seed.py && "${path.join(REPO, ".venv", "bin", "ms-hosted")}" serve --port ${new URL(API).port}`,
      cwd: __dirname,
      url: `${API}/api/repositories`, // 401 counts as up
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        DATABASE_URL: `sqlite:///${path.join(DATA_DIR, "ms-hosted.db")}`,
        E2E_DATA_DIR: DATA_DIR,
        MS_DATA_DIR: DATA_DIR,
        // Test-only key: it seals the seeded webhook secret and nothing else.
        MS_FERNET_KEY: "JRK519Il38QhKTfReGrXdR37FDdeDou9H5gakX-FWmU=",
        DASHBOARD_ORIGINS: DASHBOARD,
      },
    },
    {
      command: PROD ? "npm run build && npm run start" : "npm run dev",
      cwd: path.join(REPO, "frontend", "ms-dashboard"),
      url: `${DASHBOARD}/sign-in`,
      reuseExistingServer: false,
      timeout: 240_000,
      env: { MS_API_URL: API, NEXT_TELEMETRY_DISABLED: "1" },
    },
  ],
});
