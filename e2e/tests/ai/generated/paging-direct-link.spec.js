// spec: specs/mergesentinel-plan.md (scenario 2.3)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Paging", () => {
  test("Direct link to the last page", async ({
    pullRequestsPage: pulls,
    data,
  }) => {
    // 1. Open LIST with '&page=2'.
    await pulls.open(data.httpx.id, "page=2");
    await expect(pulls.summaryLine(27, 2, 2)).toBeVisible();
    await expect(pulls.dataRows().getByText(/^#\d+$/)).toHaveText(
      [7, 6, 5, 4, 3, 2, 1].map((n) => `#${n}`),
    );
    await expect(pulls.previousPage).toBeVisible();
    await expect(pulls.nextPage).toHaveCount(0);
    // Pages past the end are a defect, see scenario 5.6.
  });
});
