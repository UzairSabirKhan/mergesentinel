// spec: specs/mergesentinel-plan.md (scenario 1.8)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Sort by highest risk and back to newest", async ({
    httpxPulls: pulls,
  }) => {
    const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);

    // 1. On LIST select Sort 'Highest risk first' and click Apply.
    await pulls.applyFilters({ sort: "Highest risk first" });
    await expect(pulls.page).toHaveURL(/sort=risk/);
    await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
    // #4, #3, then #27 down to #10 (the twentieth row).
    await expect(rowNumbers).toHaveText([
      "#4",
      "#3",
      ...Array.from({ length: 18 }, (_, i) => `#${27 - i}`),
    ]);
    // Sort alone is not a filter.
    await expect(pulls.clearFilters).toHaveCount(0);

    // 2. Click Next.
    await pulls.nextPage.click();
    await expect(pulls.page).toHaveURL(/page=2/);
    await expect(pulls.summaryLine(27, 2, 2)).toBeVisible();
    // Unscored pull requests come last.
    await expect(rowNumbers).toHaveText(
      [9, 8, 2, 5, 1, 7, 6].map((n) => `#${n}`),
    );
    await expect(pulls.sort.locator("option:checked")).toHaveText(
      "Highest risk first",
    );

    // 3. Select 'Newest first' and click Apply.
    await pulls.applyFilters({ sort: "Newest first" });
    await expect(pulls.page).toHaveURL(/sort=newest/);
    await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
    await expect(pulls.dataRows().first().getByText(/^#\d+$/)).toHaveText("#27");
  });
});
