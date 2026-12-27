// spec: specs/mergesentinel-plan.md (scenario 5.6)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "The pager should not show a page past the last one",
    { tag: "@defect" },
    async ({ pullRequestsPage: pulls, data }) => {
      const pagerLine = pulls.pager.getByText(/page \d+ of \d+/);

      // 1. Open LIST with `&page=99`.
      await pulls.open(data.httpx.id, "page=99");
      await expect(pagerLine).toHaveText(
        /^27 pull requests · page \d+ of \d+$/,
      );
      const line = await pagerLine.innerText();
      const [, page, pages] = line.match(/page (\d+) of (\d+)/).map(Number);

      test.fail(true, "The pager reads 'page 99 of 2'");
      expect(page).toBeLessThanOrEqual(pages);
    },
  );
});
