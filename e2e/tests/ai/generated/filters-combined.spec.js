// spec: specs/mergesentinel-plan.md (scenario 1.7)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Combined filters narrow the result", async ({
    httpxPulls: pulls,
    data,
  }) => {
    const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);

    // 1. On LIST select Risk band 'Low' and Quality 'High', then click Apply.
    await pulls.applyFilters({ band: "Low", quality: "High" });
    await expect(pulls.page).toHaveURL(/band=low.*quality=high/);
    await expect(rowNumbers).toHaveText(["#5"]);
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (band: low, quality: high)",
    );

    // 2. Open LIST again. Type 'momin', select band 'Medium', status 'Analyzed',
    //    sort 'Highest risk first', then click Apply.
    await pulls.open(data.httpx.id);
    await pulls.applyFilters({
      text: "momin",
      band: "Medium",
      status: "Analyzed",
      sort: "Highest risk first",
    });
    await expect(pulls.page).toHaveURL(
      /q=momin&band=medium&status=analyzed.*sort=risk/,
    );
    await expect(pulls.summaryLine(11, 1, 1)).toBeVisible();
    await expect(rowNumbers).toHaveText(
      [27, 25, 23, 21, 19, 17, 15, 13, 11, 9, 2].map((n) => `#${n}`),
    );
    // Sort is not listed in the link.
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (q: momin, band: medium, status: analyzed)",
    );

    // 3. Open LIST again. Select band 'Critical' and status 'Pending', then click Apply.
    await pulls.open(data.httpx.id);
    await pulls.applyFilters({ band: "Critical", status: "Pending" });
    await expect(pulls.page).toHaveURL(/band=critical&status=pending/);
    await expect(pulls.noMatch).toBeVisible();
    await expect(pulls.dataRows()).toHaveCount(0);
    await expect(pulls.summaryLine(0, 1, 1)).toBeVisible();
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (band: critical, status: pending)",
    );
  });
});
