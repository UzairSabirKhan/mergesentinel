// spec: specs/mergesentinel-plan.md (scenario 5.1)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "Clear filters should reset the dropdowns",
    { tag: "@defect" },
    async ({ httpxPulls: pulls, data }) => {
      const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);
      const selectedStatus = pulls.statusFilter.locator("option:checked");

      // 1. On LIST select status 'Failed' and click Apply, then click the 'Clear filters' link.
      await pulls.applyFilters({ status: "Failed" });
      await expect(pulls.page).toHaveURL(/status=failed/);
      await expect(rowNumbers).toHaveText(["#7"]);
      await expect(selectedStatus).toHaveText("Failed");

      // Apply loads a new document. Clicking the link before React has hydrated it reloads the whole
      // page, which resets the dropdowns and hides the defect, so wait until it is interactive.
      await expect
        .poll(() =>
          pulls.clearFilters.evaluate((link) =>
            Object.keys(link).some((key) => key.startsWith("__reactProps")),
          ),
        )
        .toBe(true);
      await pulls.clearFilters.click();
      await expect(pulls.page).toHaveURL(
        new RegExp(`/pulls\\?repo=${data.httpx.id}$`),
      );
      await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
      await expect(pulls.clearFilters).toBeHidden();
      await expect(pulls.statusFilter).toBeVisible();

      test.fail(
        true,
        "The Analysis status control still reads 'Failed' after Clear filters",
      );
      await expect(selectedStatus).toHaveText("Any status");

      // Clicking Apply now must not filter by Failed again.
      await pulls.applyButton.click();
      await expect(pulls.page).toHaveURL(/sort=newest/);
      await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
      await expect(selectedStatus).toHaveText("Any status");
    },
  );
});
