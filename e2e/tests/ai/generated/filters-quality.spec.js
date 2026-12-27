// spec: specs/mergesentinel-plan.md (scenario 1.4)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("PR quality filter", async ({ httpxPulls: pulls }) => {
    const rows = pulls.dataRows();
    const rowNumbers = rows.getByText(/^#\d+$/);

    // 1. On LIST select PR Quality Category 'Low' and click Apply.
    await pulls.applyFilters({ quality: "Low" });
    await expect(pulls.page).toHaveURL(/quality=low/);
    await expect(pulls.summaryLine(3, 1, 1)).toBeVisible();
    await expect(rowNumbers).toHaveText(["#4", "#3", "#1"]);
    await expect(pulls.clearFilters).toHaveText("Clear filters (quality: low)");

    // 2. Select 'Medium' and click Apply.
    await pulls.applyFilters({ quality: "Medium" });
    await expect(pulls.page).toHaveURL(/quality=medium/);
    await expect(pulls.summaryLine(21, 1, 2)).toBeVisible();

    // 3. Select 'High' and click Apply.
    await pulls.applyFilters({ quality: "High" });
    await expect(pulls.page).toHaveURL(/quality=high/);
    await expect(rows).toHaveCount(1);
    await expect(rows.getByRole("link")).toHaveAccessibleName(
      "#5 Fix a typo in the README",
    );
  });
});
