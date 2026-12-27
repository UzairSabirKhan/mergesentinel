// spec: specs/mergesentinel-plan.md (scenario 2.1)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Paging", () => {
  test("Next and Previous move between the two pages", async ({
    httpxPulls: pulls,
  }) => {
    const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);

    // 1. On LIST click Next.
    await pulls.nextPage.click();
    await expect(pulls.page).toHaveURL(/page=2/);
    await expect(pulls.summaryLine(27, 2, 2)).toBeVisible();
    await expect(rowNumbers).toHaveText(
      [7, 6, 5, 4, 3, 2, 1].map((n) => `#${n}`),
    );
    await expect(pulls.previousPage).toBeVisible();
    await expect(pulls.nextPage).toHaveCount(0);

    // 2. Click Previous.
    await pulls.previousPage.click();
    await expect(pulls.page).toHaveURL(/page=1/);
    await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
    await expect(rowNumbers).toHaveText(
      Array.from({ length: 20 }, (_, i) => `#${27 - i}`),
    );
    await expect(pulls.nextPage).toBeVisible();
    await expect(pulls.previousPage).toHaveCount(0);
  });
});
