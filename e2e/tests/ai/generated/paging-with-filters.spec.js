// spec: specs/mergesentinel-plan.md (scenario 2.2)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Paging", () => {
  test("Paging keeps filters and applying a filter returns to page 1", async ({
    httpxPulls: pulls,
  }) => {
    // 1. On LIST click Next, then select band 'Medium' and click Apply.
    await pulls.nextPage.click();
    await expect(pulls.page).toHaveURL(/page=2/);
    await expect(pulls.summaryLine(27, 2, 2)).toBeVisible();
    await pulls.applyFilters({ band: "Medium" });
    await expect(pulls.page).toHaveURL(/band=medium/);
    await expect(pulls.summaryLine(21, 1, 2)).toBeVisible();
    await expect(pulls.dataRows().getByText(/^#\d+$/)).toHaveText(
      Array.from({ length: 20 }, (_, i) => `#${27 - i}`),
    );

    // 2. Click Next.
    await pulls.nextPage.click();
    await expect(pulls.page).toHaveURL(/band=medium/);
    await expect(pulls.page).toHaveURL(/page=2/);
    await expect(pulls.summaryLine(21, 2, 2)).toBeVisible();
    await expect(pulls.dataRows().getByText(/^#\d+$/)).toHaveText(["#2"]);
    await expect(pulls.clearFilters).toHaveText("Clear filters (band: medium)");
  });
});
