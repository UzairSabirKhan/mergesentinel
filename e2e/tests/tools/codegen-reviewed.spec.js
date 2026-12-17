// The Codegen recording (codegen-raw.spec.js) after review, rewritten on the page objects.
const { test, expect } = require("../../fixtures");

test(
  "TC15 PR #1 report shows Low risk and the transports->client violation (recorded, reviewed)",
  { tag: "@regression" },
  async ({ repositoriesPage, pullRequestsPage, reportPage, data }) => {
    await repositoriesPage.open();
    await repositoriesPage.openRepository(data.httpx.fullName);
    await expect(pullRequestsPage.page).toHaveURL(/\/pulls\?repo=/);

    await pullRequestsPage.applyFilters({ band: "Low" });
    await expect(pullRequestsPage.page).toHaveURL(/band=low/);

    await pullRequestsPage.openPullRequest(1);
    await expect(reportPage.heading).toContainText("#1");
    await expect(reportPage.riskCard).toContainText("0.01");
    await expect(reportPage.riskCard).toContainText("Low");
    await expect(reportPage.violationsCard.getByRole("heading")).toHaveText(
      "New violations (3)",
    );
    await expect(reportPage.violation("deny:transports->client")).toContainText(
      "High",
    );
  },
);
