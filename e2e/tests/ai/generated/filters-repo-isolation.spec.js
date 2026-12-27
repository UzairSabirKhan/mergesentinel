// spec: specs/mergesentinel-plan.md (scenario 1.12)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Unknown or other-tenant repository id falls back without leaking data", async ({
    page,
    pullRequestsPage: pulls,
    data,
  }) => {
    const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);

    // 1. Open LIST for a repository that belongs to another tenant.
    await pulls.open(data.otherTenant.id);
    await expect(pulls.heading).toHaveText(
      "Pull Requests UzairSabirKhan/express-lite",
    );
    await expect(rowNumbers).toHaveText(["#2", "#1"]);
    await expect(page.getByText("other-org/secret-service")).toHaveCount(0);
    await expect(page.getByText("Rotate the secret service keys")).toHaveCount(0);

    // 2. Open '/pulls?repo=nonexistent'.
    await pulls.open("nonexistent");
    await expect(pulls.heading).toHaveText(
      "Pull Requests UzairSabirKhan/express-lite",
    );
    await expect(rowNumbers).toHaveText(["#2", "#1"]);
    await expect(pulls.summaryLine(2, 1, 1)).toBeVisible();
  });
});
