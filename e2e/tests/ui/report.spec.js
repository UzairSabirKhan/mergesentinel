// M5 (demo subset of FR5.1-FR5.6): the report of one pull request in each analysis state.
const { test, expect } = require("../../fixtures");

test.describe("Analysed pull request #1", () => {
  test.beforeEach(async ({ reportPage, data }) => {
    await reportPage.open(data.pr1.id);
  });

  test(
    "TC24 the report shows status, risk, change impact, CDI and the advisory note",
    { tag: "@regression" },
    async ({ reportPage, data }) => {
      await expect(reportPage.heading).toHaveText(`#1 ${data.pr1.title}`);
      await expect(reportPage.summary).toContainText(
        "demo/transport-shortcut → master",
      );
      await expect(reportPage.summary).toContainText("Analyzed");
      await expect(reportPage.summary).toContainText("Low quality");
      await expect(reportPage.riskCard).toContainText("0.01");
      await expect(reportPage.riskCard).toContainText("baseline model");
      await expect(reportPage.riskCard.getByRole("row")).toHaveCount(3); // one per contribution
      await expect(reportPage.changeImpactCard).toContainText("0.60");
      await expect(reportPage.changeImpactCard).toContainText(
        "2 direct dependents, 34 indirect, 5 modules affected",
      );
      await expect(reportPage.changeImpactCard).toContainText("+0.21");
      await expect(reportPage.violationsCard.getByRole("listitem")).toHaveCount(
        3,
      );
      await expect(
        reportPage.violation("deny:transports->client"),
      ).toContainText("High");
      await expect(
        reportPage.violation("deny:transports->client"),
      ).toContainText("httpx/_transports/default.py:38");
      await expect(reportPage.notAdvisoryNote).toBeVisible();
    },
  );

  // Known defect DEF-01: marked as an expected failure until it is fixed; it then reports as "unexpectedly passed".
  test(
    "TC25 CDI component deltas are shown rounded (DEF-01)",
    { tag: ["@regression", "@defect"] },
    async ({ reportPage }) => {
      test.fail(true, "DEF-01: the duplication delta is printed unrounded");
      await expect(reportPage.changeImpactCard).not.toContainText(
        "-0.0006051730189661209",
      );
    },
  );

  test(
    "TC26 the back link returns to the pull request list",
    { tag: "@regression" },
    async ({ reportPage, pullRequestsPage, data }) => {
      await reportPage.backLink.click();
      await expect(pullRequestsPage.page).toHaveURL(
        new RegExp(`/pulls\\?repo=${data.httpx.id}$`),
      );
    },
  );
});

test(
  "TC27 a failed analysis shows its reason and no report cards",
  { tag: ["@regression", "@negative"] },
  async ({ reportPage, data }) => {
    const failed = data.pullRequest(data.httpx, 7);
    await reportPage.open(failed.id);
    await expect(reportPage.failureAlert).toContainText(
      `Analysis failed: ${failed.failureReason}`,
    );
    await expect(reportPage.summary).toContainText("Failed");
    await expect(reportPage.riskCard).toHaveCount(0);
  },
);

test(
  "TC28 a pending analysis says so and shows no report cards",
  { tag: "@regression" },
  async ({ reportPage, data }) => {
    await reportPage.open(data.pullRequest(data.httpx, 6).id);
    await expect(reportPage.pendingNotice).toBeVisible();
    await expect(reportPage.summary).toContainText("Pending");
    await expect(reportPage.violationsCard).toHaveCount(0);
  },
);

test(
  "TC29 another organization's pull request is not found",
  { tag: ["@regression", "@negative"] },
  async ({ page, data }) => {
    await page.goto(`/pulls/${data.otherTenant.pullRequests[0].id}`);
    await expect(page.getByText("This page could not be found")).toBeVisible(); // Next.js 404 page
    await expect(
      page.getByText(data.otherTenant.pullRequests[0].title),
    ).toHaveCount(0);
  },
);
