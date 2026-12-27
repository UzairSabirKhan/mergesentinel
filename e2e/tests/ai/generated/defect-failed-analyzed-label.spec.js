// spec: specs/mergesentinel-plan.md (scenario 5.9)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "A failed analysis should not be labelled 'analyzed'",
    { tag: "@defect" },
    async ({ reportPage, data }) => {
      // 1. Open REPORT(e2e000000000000000000000000p0007).
      await reportPage.open(data.pullRequest(data.httpx, 7).id);
      await expect(reportPage.heading).toHaveText(
        "#7 Experimental HTTP/3 support",
      );
      await expect(
        reportPage.summary.getByText("Failed", { exact: true }),
      ).toBeVisible();
      await expect(reportPage.failureAlert).toHaveText(
        "Analysis failed: git fetch failed: the head commit is no longer on GitHub. Push a new commit to analyse again.",
      );

      test.fail(
        true,
        "The header of a failed analysis says 'analyzed <time>', because the API returns the run's finish time as analyzed_at whatever the status",
      );
      await expect(reportPage.summary).not.toContainText(/analyzed/i);
    },
  );
});
