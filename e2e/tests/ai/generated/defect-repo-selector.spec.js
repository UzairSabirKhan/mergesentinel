// spec: specs/mergesentinel-plan.md (scenario 5.2)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "Header repository selector should match the page: opening a repository link",
    { tag: "@defect" },
    async ({ page, pullRequestsPage: pulls, data }) => {
      const selector = pulls.topBar.repositorySelector;
      const selected = selector.locator("option:checked");

      // 1. In a fresh session with no `ms_repo` cookie, open LIST.
      const cookies = await page.context().cookies();
      expect(cookies.map((cookie) => cookie.name)).not.toContain("ms_repo");
      await pulls.open(data.httpx.id);
      await expect(pulls.heading).toContainText(data.httpx.fullName);
      await expect(selector).toBeVisible();
      await expect(selected).toHaveCount(1);

      test.fail(
        true,
        "The header selector shows express-lite on a page that shows httpx",
      );
      await expect(selected).toHaveText(data.httpx.fullName);
    },
  );

  test(
    "Header repository selector should match the page: choosing a repository in the selector",
    { tag: "@defect" },
    async ({ page, pullRequestsPage: pulls, data }) => {
      const selector = pulls.topBar.repositorySelector;
      const selected = selector.locator("option:checked");

      // 2. Open `/pulls` (shows express-lite) and choose UzairSabirKhan/httpx in the header selector.
      const cookies = await page.context().cookies();
      expect(cookies.map((cookie) => cookie.name)).not.toContain("ms_repo");
      await page.goto("/pulls");
      await expect(pulls.heading).toContainText(data.expressLite.fullName);
      await expect(selected).toHaveText(data.expressLite.fullName);

      await pulls.topBar.selectRepository(data.httpx.fullName);
      await expect(pulls.heading).toContainText(data.httpx.fullName);

      test.fail(
        true,
        "The header selector stays on express-lite after httpx is chosen, until a reload",
      );
      await expect(selected).toHaveText(data.httpx.fullName);
    },
  );
});
