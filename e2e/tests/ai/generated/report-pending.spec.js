// spec: specs/mergesentinel-plan.md (scenario 3.5)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request report", () => {
  test("Pending report has no results", async ({ reportPage, data }) => {
    const { summary } = reportPage;

    // 1. Open REPORT(e2e000000000000000000000000p0006).
    await reportPage.open(data.pullRequest(data.httpx, 6).id);
    await expect(reportPage.page).toHaveURL(
      /\/pulls\/e2e000000000000000000000000p0006$/,
    );
    await expect(reportPage.heading).toHaveText("#6 Bump certifi");
    await expect(summary.getByText("Pending", { exact: true })).toBeVisible();
    await expect(reportPage.pendingNotice).toHaveText(
      "Analysis is pending; this page shows the report once it finishes.",
    );
    await expect(reportPage.riskCard).toHaveCount(0);
    await expect(reportPage.changeImpactCard).toHaveCount(0);
    await expect(reportPage.violationsCard).toHaveCount(0);
    await expect(summary.getByText(/quality$/)).toHaveCount(0);
    await expect(summary).not.toContainText("analyzed");
  });
});
