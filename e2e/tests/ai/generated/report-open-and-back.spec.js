// spec: specs/mergesentinel-plan.md (scenario 3.1)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request report", () => {
  test("Open a report from the filtered list and return", async ({
    httpxPulls: pulls,
    reportPage,
    data,
  }) => {
    const { page } = pulls;
    const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);
    const link = page.getByRole("link", {
      name: "#4 Rewrite the transport layer",
    });
    const reportUrl = /\/pulls\/e2e000000000000000000000000p0004$/;
    const reportHeading = "#4 Rewrite the transport layer";

    // 1. On LIST select band 'Critical', click Apply, then click the link '#4 Rewrite the transport layer'.
    await pulls.applyFilters({ band: "Critical" });
    await expect(page).toHaveURL(/band=critical/);
    await link.click();
    await expect(page).toHaveURL(reportUrl);
    await expect(reportPage.heading).toHaveText(reportHeading);

    // 2. Use browser Back.
    await page.goBack();
    await expect(page).toHaveURL(/band=critical/);
    await expect(pulls.bandFilter).toHaveValue("critical");
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (band: critical)",
    );
    await expect(rowNumbers).toHaveText(["#4"]);

    // 3. Open the report again and click '← Pull requests'.
    await link.click();
    await expect(page).toHaveURL(reportUrl);
    await reportPage.backLink.click();
    await expect(page).toHaveURL(
      new RegExp(`/pulls\\?repo=${data.httpx.id}$`),
    );
    await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
    await expect(pulls.clearFilters).toHaveCount(0);

    // 4. Click Next, then open '#4 Rewrite the transport layer'.
    await pulls.nextPage.click();
    await expect(page).toHaveURL(/page=2/);
    await expect(pulls.summaryLine(27, 2, 2)).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(reportUrl);
    await expect(reportPage.heading).toHaveText(reportHeading);
  });
});
