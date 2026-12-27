// spec: specs/mergesentinel-plan.md (scenario 1.3)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Analysis status filter", async ({ httpxPulls: pulls }) => {
    const rows = pulls.dataRows();
    const cells = rows.first().getByRole("cell");

    // 1. On LIST select Analysis status 'Pending' and click Apply.
    await pulls.applyFilters({ status: "Pending" });
    await expect(pulls.page).toHaveURL(/status=pending/);
    await expect(rows).toHaveCount(1);
    await expect(rows.getByRole("link")).toHaveAccessibleName("#6 Bump certifi");
    await expect(cells.nth(4)).toHaveText("—"); // Risk
    await expect(cells.nth(5)).toHaveText("—"); // New violations
    await expect(cells.nth(6)).toHaveText("—"); // Quality
    await expect(cells.nth(7)).toHaveText("Pending");
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (status: pending)",
    );

    // 2. Select 'Failed' and click Apply.
    await pulls.applyFilters({ status: "Failed" });
    await expect(pulls.page).toHaveURL(/status=failed/);
    await expect(rows).toHaveCount(1);
    await expect(rows.getByRole("link")).toHaveAccessibleName(
      "#7 Experimental HTTP/3 support",
    );
    await expect(cells.nth(4)).toHaveText("—");
    await expect(cells.nth(5)).toHaveText("—");
    await expect(cells.nth(6)).toHaveText("—");
    await expect(cells.nth(7)).toHaveText("Failed");
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (status: failed)",
    );

    // 3. Select 'Analyzed' and click Apply.
    await pulls.applyFilters({ status: "Analyzed" });
    await expect(pulls.page).toHaveURL(/status=analyzed/);
    await expect(pulls.summaryLine(25, 1, 2)).toBeVisible();
    await expect(rows).toHaveCount(20);
  });
});
