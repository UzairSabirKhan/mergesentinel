const { defineConfig, devices } = require("@playwright/test");

const DASHBOARD = process.env.DASHBOARD_URL ?? "http://localhost:3000";
const API = process.env.API_URL ?? "http://127.0.0.1:8000";

module.exports = defineConfig({
  testDir: "./tests",
  fullyParallel: true,
  reporter: [["html", { open: "never" }], ["list"]],
  use: {
    baseURL: DASHBOARD,
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "setup", testMatch: /global\.setup\.js/ },
    { name: "api", testMatch: /.*\.api\.spec\.js/, use: { baseURL: API } },
    ...["chromium", "firefox", "webkit"].map((name) => ({
      name,
      testIgnore: [/.*\.api\.spec\.js/, /global\.setup\.js/],
      dependencies: ["setup"],
      use: {
        ...devices[
          {
            chromium: "Desktop Chrome",
            firefox: "Desktop Firefox",
            webkit: "Desktop Safari",
          }[name]
        ],
        storageState: "playwright/.auth/user.json",
      },
    })),
  ],
});
