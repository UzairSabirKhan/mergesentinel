// spec: specs/mergesentinel-plan.md (scenario 1.2)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Risk band filter, all four bands", async ({ httpxPulls: pulls }) => {
    const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);
    const firstRowCells = pulls.dataRows().first().getByRole("cell");

    // 1. On LIST select Risk band 'Low' and click Apply.
    await pulls.applyFilters({ band: "Low" });
    await expect(pulls.page).toHaveURL(/band=low/);
    await expect(pulls.summaryLine(2, 1, 1)).toBeVisible();
    await expect(rowNumbers).toHaveText(["#5", "#1"]);
    await expect(pulls.clearFilters).toHaveText("Clear filters (band: low)");

    // 2. Select 'Medium' and click Apply.
    await pulls.applyFilters({ band: "Medium" });
    await expect(pulls.page).toHaveURL(/band=medium/);
    await expect(pulls.summaryLine(21, 1, 2)).toBeVisible();
    await expect(rowNumbers).toHaveText(
      Array.from({ length: 20 }, (_, i) => `#${27 - i}`),
    );
    await expect(pulls.clearFilters).toHaveText("Clear filters (band: medium)");

    // 3. Select 'High' and click Apply.
    await pulls.applyFilters({ band: "High" });
    await expect(pulls.page).toHaveURL(/band=high/);
    // Singular or plural: the wrong plural is covered by scenario 5.5.
    await expect(
      pulls.pager.getByText(/^1 pull requests? · page 1 of 1$/),
    ).toBeVisible();
    await expect(rowNumbers).toHaveText(["#3"]);
    await expect(firstRowCells.nth(4)).toHaveText(/^0\.71\s*High$/);

    // 4. Select 'Critical' and click Apply.
    await pulls.applyFilters({ band: "Critical" });
    await expect(pulls.page).toHaveURL(/band=critical/);
    await expect(rowNumbers).toHaveText(["#4"]);
    await expect(firstRowCells.nth(4)).toHaveText(/^0\.91\s*Critical$/);
    await expect(firstRowCells.nth(5)).toHaveText("2");
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (band: critical)",
    );
  });
});
