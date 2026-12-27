// spec: specs/mergesentinel-plan.md (scenario 5.3)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "Menu navigation from a report should keep the repository",
    { tag: "@defect" },
    async ({ httpxPulls: pulls, data }) => {
      // 1. In a fresh session, open LIST, click Next, open '#4 Rewrite the transport layer',
      //    then click 'Pull Requests' in the left menu.
      await pulls.nextPage.click();
      await expect(pulls.summaryLine(27, 2, 2)).toBeVisible();

      await pulls.openPullRequest(4);
      await expect(pulls.heading).toHaveText("#4 Rewrite the transport layer");

      await pulls.menu.open("Pull Requests");
      await expect(pulls.page).toHaveURL(/\/pulls(\?[^/]*)?$/);
      await expect(pulls.heading).toContainText("Pull Requests");

      test.fail(
        true,
        "The menu link from a report has no repo parameter, so the list shows express-lite",
      );
      await expect(pulls.heading).toContainText(data.httpx.fullName);
    },
  );
});
