// spec: specs/mergesentinel-plan.md (scenario 1.10)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Filters are held in the URL", async ({ page, httpxPulls: pulls }) => {
    const selectedBand = pulls.bandFilter.locator("option:checked");

    // 1. On LIST select band 'Medium' and click Apply, then reload the page.
    await pulls.applyFilters({ band: "Medium" });
    await expect(page).toHaveURL(/band=medium/);
    await expect(pulls.summaryLine(21, 1, 2)).toBeVisible();
    await page.reload();
    await expect(page).toHaveURL(/band=medium/);
    await expect(selectedBand).toHaveText("Medium");
    await expect(pulls.summaryLine(21, 1, 2)).toBeVisible();

    // 2. Click Next, then use browser Back.
    await pulls.nextPage.click();
    await expect(page).toHaveURL(/page=2/);
    await expect(pulls.summaryLine(21, 2, 2)).toBeVisible();
    await page.goBack();
    await expect(page).not.toHaveURL(/page=2/);
    await expect(page).toHaveURL(/band=medium/);
    await expect(pulls.summaryLine(21, 1, 2)).toBeVisible();
    await expect(selectedBand).toHaveText("Medium");
  });
});
