// spec: specs/mergesentinel-plan.md (scenario 5.5)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "Counts of one should be singular: pager",
    { tag: "@defect" },
    async ({ httpxPulls: pulls }) => {
      const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);
      const pagerLine = pulls.pager.getByText(/page \d+ of \d+/);

      // 1. On LIST select Risk band 'High' and click Apply.
      await pulls.applyFilters({ band: "High" });
      await expect(pulls.page).toHaveURL(/band=high/);
      await expect(rowNumbers).toHaveText(["#3"]);
      await expect(pagerLine).toHaveText(/^1 pull requests? · page 1 of 1$/);

      test.fail(true, "The pager reads '1 pull requests'");
      await expect(pagerLine).toHaveText("1 pull request · page 1 of 1");
    },
  );

  test(
    "Counts of one should be singular: Change Impact",
    { tag: "@defect" },
    async ({ reportPage, data }) => {
      const counts = reportPage.changeImpactCard.getByText(
        /direct dependents?, .* affected$/,
      );

      // 2. Open REPORT(e2e000000000000000000000000p0003).
      await reportPage.open(data.pullRequest(data.httpx, 3).id);
      await expect(counts).toHaveText(
        /^1 direct dependents?, 3 indirect, 1 modules? affected$/,
      );

      test.fail(true, "Change Impact reads '1 direct dependents' and '1 modules'");
      await expect(counts).toHaveText(
        "1 direct dependent, 3 indirect, 1 module affected",
      );
    },
  );
});
