// spec: specs/mergesentinel-plan.md (scenario 1.9)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Clear filters restores the full list", async ({
    httpxPulls: pulls,
    data,
  }) => {
    const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);

    // 1. On LIST type 'typo', select band 'Low' and sort 'Highest risk first', then click Apply.
    await pulls.applyFilters({
      text: "typo",
      band: "Low",
      sort: "Highest risk first",
    });
    await expect(pulls.page).toHaveURL(/q=typo&band=low.*sort=risk/);
    await expect(rowNumbers).toHaveText(["#5"]);
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (q: typo, band: low)",
    );

    // 2. Click the 'Clear filters' link.
    await pulls.clearFilters.click();
    // Exactly LIST, with no other query parameters.
    await expect(pulls.page).toHaveURL(`/pulls?repo=${data.httpx.id}`);
    await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
    await expect(pulls.dataRows().first().getByText(/^#\d+$/)).toHaveText("#27");
    await expect(pulls.clearFilters).toHaveCount(0);
    // The dropdown values are not asserted here; see scenario 5.1.
  });
});
