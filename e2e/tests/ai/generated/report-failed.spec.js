// spec: specs/mergesentinel-plan.md (scenario 3.6)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request report", () => {
  test("Failed report shows the reason", async ({ reportPage, data }) => {
    // 1. Open REPORT(e2e000000000000000000000000p0007).
    await reportPage.open(data.pullRequest(data.httpx, 7).id);
    await expect(reportPage.page).toHaveURL(
      /\/pulls\/e2e000000000000000000000000p0007$/,
    );
    await expect(reportPage.heading).toHaveText(
      "#7 Experimental HTTP/3 support",
    );
    await expect(
      reportPage.summary.getByText("Failed", { exact: true }),
    ).toBeVisible();
    await expect(reportPage.failureAlert).toHaveText(
      "Analysis failed: git fetch failed: the head commit is no longer on GitHub. Push a new commit to analyse again.",
    );
    await expect(reportPage.riskCard).toHaveCount(0);
    await expect(reportPage.changeImpactCard).toHaveCount(0);
    await expect(reportPage.violationsCard).toHaveCount(0);
  });
});
