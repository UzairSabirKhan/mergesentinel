// spec: specs/mergesentinel-plan.md (scenario 3.8)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request report", () => {
  test("Report from the second repository links back to it", async ({
    reportPage,
    pullRequestsPage,
    data,
  }) => {
    const { page, summary, riskCard } = reportPage;

    // 1. Open `/pulls/e2e000000000000000000000000p0101`.
    await reportPage.open("e2e000000000000000000000000p0101");
    await expect(page).toHaveURL(/\/pulls\/e2e000000000000000000000000p0101$/);
    await expect(reportPage.heading).toHaveText(
      "#1 Add request timeouts to the router",
    );
    await expect(summary).toContainText("feature/router-timeouts → main");
    await expect(riskCard.getByText("0.20", { exact: true })).toBeVisible();
    await expect(riskCard.getByText("Low", { exact: true })).toBeVisible();
    await expect(
      summary.getByText("High quality", { exact: true }),
    ).toBeVisible();

    // 2. Click '← Pull requests'.
    await reportPage.backLink.click();
    await expect(page).toHaveURL(
      new RegExp(`/pulls\\?repo=${data.expressLite.id}$`),
    );
    await expect(pullRequestsPage.heading).toHaveText(
      "Pull Requests UzairSabirKhan/express-lite",
    );
    await expect(pullRequestsPage.dataRows()).toHaveCount(2);
  });
});
