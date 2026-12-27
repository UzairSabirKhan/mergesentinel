// spec: specs/mergesentinel-plan.md (scenario 3.4)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request report", () => {
  test("Analyzed reports without violations", async ({ reportPage, data }) => {
    const { summary, riskCard, changeImpactCard, violationsCard } = reportPage;
    const noViolationsHeading = violationsCard.getByRole("heading", {
      name: "New violations (0)",
    });

    // 1. Open REPORT(e2e000000000000000000000000p0003).
    await reportPage.open(data.pullRequest(data.httpx, 3).id);
    await expect(reportPage.page).toHaveURL(
      /\/pulls\/e2e000000000000000000000000p0003$/,
    );
    await expect(reportPage.heading).toContainText("#3 ");
    await expect(riskCard.getByText("0.71", { exact: true })).toBeVisible();
    await expect(riskCard.getByText("High", { exact: true })).toBeVisible();
    await expect(
      summary.getByText("Low quality", { exact: true }),
    ).toBeVisible();
    await expect(noViolationsHeading).toBeVisible();
    await expect(
      violationsCard.getByText("This pull request introduces no violations."),
    ).toBeVisible();
    await expect(violationsCard.getByRole("listitem")).toHaveCount(0);
    await expect(
      changeImpactCard.getByText("0.20", { exact: true }),
    ).toBeVisible();
    // The wording of the two counts of 1 is not asserted (scenario 5.5).
    await expect(changeImpactCard).toContainText(", 3 indirect,");

    // 2. Open REPORT(e2e0000000000000000000000000f008).
    await reportPage.open("e2e0000000000000000000000000f008");
    await expect(reportPage.page).toHaveURL(
      /\/pulls\/e2e0000000000000000000000000f008$/,
    );
    await expect(reportPage.heading).toHaveText("#8 Maintenance change 08");
    await expect(riskCard.getByText("0.45", { exact: true })).toBeVisible();
    await expect(riskCard.getByText("Medium", { exact: true })).toBeVisible();
    await expect(
      summary.getByText("Medium quality", { exact: true }),
    ).toBeVisible();
    await expect(noViolationsHeading).toBeVisible();
  });
});
