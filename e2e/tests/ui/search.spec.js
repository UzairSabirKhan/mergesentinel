// Global search in the top bar (FR2.3): hooks, groups, tags and data-driven terms.
const { test, expect } = require("../../fixtures");
const terms = require("../../test-data/search-terms.json");

test.describe("Global search (FR2.3)", () => {
  test.beforeAll(() => console.log("Search suite starts (once per worker)"));

  test.beforeEach(async ({ repositoriesPage }) => {
    await repositoriesPage.open();
    await repositoriesPage.topBar.focusSearchWithShortcut();
  });

  test(
    "TC08 Ctrl+K moves focus to the search box",
    { tag: "@smoke" },
    async ({ repositoriesPage }) => {
      await expect(repositoriesPage.topBar.searchBox).toBeFocused();
    },
  );

  test(
    "TC12 finds PR #1 by number and opens its report",
    { tag: ["@smoke", "@regression"] },
    async ({ repositoriesPage, reportPage, data }) => {
      await repositoriesPage.page.keyboard.type("#1");
      await repositoriesPage.topBar.openResult(
        /#1 Reuse the client's default sentinel/,
      );
      await expect(reportPage.page).toHaveURL(
        new RegExp(`/pulls/${data.pr1.id}$`),
      );
      await expect(reportPage.heading).toContainText(data.pr1.title);
    },
  );

  test(
    "TC13 finds a repository by name and opens its pull requests",
    { tag: "@regression" },
    async ({ repositoriesPage, pullRequestsPage, data }) => {
      await repositoriesPage.page.keyboard.type("httpx");
      await repositoriesPage.topBar.openResult(data.httpx.fullName);
      await expect(pullRequestsPage.heading).toContainText(data.httpx.fullName);
    },
  );

  test(
    'TC14 unknown text shows "No matches" and Escape clears it',
    { tag: "@negative" },
    async ({ repositoriesPage }) => {
      const bar = repositoriesPage.topBar;
      await repositoriesPage.page.keyboard.type("zzz-no-such-thing");
      await expect(bar.noMatches).toBeVisible();
      await bar.clearSearchWithEscape();
      await expect(bar.searchBox).toHaveValue("");
      await expect(bar.noMatches).toBeHidden();
    },
  );

  test.describe("Data-driven terms", () => {
    for (const t of terms) {
      test(
        `TC35 search: ${t.case}`,
        { tag: "@regression" },
        async ({ repositoriesPage }) => {
          const bar = repositoriesPage.topBar;
          await bar.search(t.term);
          const expected = [...t.repositories, ...t.pullRequests];
          if (expected.length === 0) {
            await expect(bar.noMatches).toBeVisible();
            return;
          }
          await expect(bar.resultLinks()).toHaveCount(expected.length);
          for (const [i, name] of expected.entries()) {
            await expect(bar.resultLinks().nth(i)).toContainText(name);
          }
        },
      );
    }
  });

  test.afterEach(async ({ page }, testInfo) => {
    await page.screenshot({ path: testInfo.outputPath("finish.png") });
  });

  test.afterAll(() => console.log("Search suite ends (once per worker)"));
});
