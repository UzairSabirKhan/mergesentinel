// spec: specs/mergesentinel-plan.md (scenario 1.11)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Invalid filter values in the URL show the error page", async ({
    page,
    pullRequestsPage: pulls,
    data,
  }) => {
    const alert = page.getByRole("main").getByRole("alert");
    const tryAgain = alert.getByRole("button", { name: "Try again" });

    // 1. Open LIST with '&band=bogus' appended.
    await pulls.open(data.httpx.id, "band=bogus");
    await expect(alert).toContainText("This page could not be loaded.");
    await expect(tryAgain).toBeVisible();
    await expect(pulls.table).toHaveCount(0);
    // The detail text below the message is dev-server only, so it is not asserted.

    // 2. Repeat separately with '&sort=bogus', '&page=0', '&page=abc' and a 201-letter 'q'.
    const queries = ["sort=bogus", "page=0", "page=abc", `q=${"a".repeat(201)}`];
    for (const query of queries) {
      await pulls.open(data.httpx.id, query);
      await expect(alert).toContainText("This page could not be loaded.");
      await expect(tryAgain).toBeVisible();
    }

    // 3. Click 'Try again'.
    const url = page.url();
    await tryAgain.click();
    await expect(alert).toContainText("This page could not be loaded.");
    await expect(tryAgain).toBeVisible();
    await expect(page).toHaveURL(url);
  });
});
