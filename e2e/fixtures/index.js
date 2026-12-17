// Custom fixtures: page objects, the seeded data, and an API client with a real session token.
const {
  test: base,
  expect,
  request: playwrightRequest,
} = require("@playwright/test");
const { SignInPage } = require("../pages/SignInPage");
const { RepositoriesPage } = require("../pages/RepositoriesPage");
const { PullRequestsPage } = require("../pages/PullRequestsPage");
const { ReportPage } = require("../pages/ReportPage");
const { PolicyValidatorPage } = require("../pages/PolicyValidatorPage");
const seed = require("../test-data/seed.json");

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const [httpx, expressLite, otherTenant] = seed.repositories;
const data = {
  seed,
  httpx,
  expressLite,
  otherTenant,
  pr1: httpx.pullRequests[0],
  pullRequest: (repo, number) =>
    repo.pullRequests.find((p) => p.number === number),
};

const test = base.extend({
  // Built-in fixtures (page, request, browserName) are reused; these are added on top.
  data: async ({}, use) => use(data),

  signInPage: async ({ page }, use) => use(new SignInPage(page)),
  repositoriesPage: async ({ page }, use) => use(new RepositoriesPage(page)),
  pullRequestsPage: async ({ page }, use) => use(new PullRequestsPage(page)),
  reportPage: async ({ page }, use) => use(new ReportPage(page)),
  validatorPage: async ({ page }, use) => use(new PolicyValidatorPage(page)),

  /** The Pull Requests page, already open on the httpx repository. */
  httpxPulls: async ({ pullRequestsPage }, use) => {
    await pullRequestsPage.open(httpx.id);
    await use(pullRequestsPage);
  },

  /** A Clerk session token taken from the signed-in browser (they live about 60 s, so one per test). */
  apiToken: async ({ page }, use) => {
    if (process.env.E2E_API_TOKEN) return use(process.env.E2E_API_TOKEN); // offline API checks only
    await page.goto("/repositories");
    await page.waitForFunction(
      () => window.Clerk?.loaded && window.Clerk.session,
    );
    await use(await page.evaluate(() => window.Clerk.session.getToken()));
  },

  /** The MergeSentinel API with no credentials. */
  anonymousApi: async ({}, use) => {
    const context = await playwrightRequest.newContext({ baseURL: API_URL });
    await use(context);
    await context.dispose();
  },

  /** The MergeSentinel API as the signed-in test user. */
  api: async ({ apiToken }, use) => {
    const context = await playwrightRequest.newContext({
      baseURL: API_URL,
      extraHTTPHeaders: { Authorization: `Bearer ${apiToken}` },
    });
    await use(context);
    await context.dispose();
  },
});

module.exports = { test, expect, data, API_URL };
