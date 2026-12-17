// M2 (demo subset): the organization's repositories (FR2.5), tenant isolation.
const { test, expect } = require("../../fixtures");
const { BasePage } = require("../../pages/BasePage");

test.beforeEach(async ({ repositoriesPage }) => {
  await repositoriesPage.open();
});

test(
  "TC04 signed-in member sees the onboarded repositories",
  { tag: "@smoke" },
  async ({ repositoriesPage, data }) => {
    await expect(repositoriesPage.page).toHaveTitle(
      BasePage.titleOf("Repositories"),
    );
    await expect(repositoriesPage.dataRows()).toHaveCount(2);
    await expect(repositoriesPage.row(data.httpx.fullName)).toContainText(
      "Baseline",
    );
    await expect(repositoriesPage.row(data.httpx.fullName)).toContainText("25"); // analyzed PRs
    await expect(repositoriesPage.row(data.expressLite.fullName)).toContainText(
      "Repository-specific",
    );
  },
);

test(
  "TC19 another organization's repository is never listed",
  { tag: ["@regression", "@negative"] },
  async ({ repositoriesPage, data }) => {
    await expect(repositoriesPage.row(data.otherTenant.fullName)).toHaveCount(
      0,
    );
    await expect(
      repositoriesPage.topBar.repositorySelector.locator("option"),
    ).toHaveCount(2);
  },
);

test(
  "TC20 a repository link opens its pull requests",
  { tag: "@regression" },
  async ({ repositoriesPage, pullRequestsPage, data }) => {
    await repositoriesPage.openRepository(data.httpx.fullName);
    await expect(pullRequestsPage.page).toHaveURL(
      new RegExp(`/pulls\\?repo=${data.httpx.id}$`),
    );
    await expect(pullRequestsPage.heading).toContainText(data.httpx.fullName);
  },
);
