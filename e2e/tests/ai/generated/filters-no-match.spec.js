// spec: specs/mergesentinel-plan.md (scenario 1.6)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("No matching results", async ({ page, httpxPulls: pulls }) => {
    // 1. On LIST type 'zzz-no-such-pr' and click Apply.
    await pulls.applyFilters({ text: "zzz-no-such-pr" });
    await expect(pulls.page).toHaveURL(/q=zzz-no-such-pr/);
    await expect(pulls.noMatch).toBeVisible();
    await expect(pulls.dataRows()).toHaveCount(0);
    await expect(pulls.summaryLine(0, 1, 1)).toBeVisible();
    await expect(pulls.nextPage).toHaveCount(0);
    await expect(pulls.previousPage).toHaveCount(0);
    await expect(pulls.clearFilters).toHaveText(
      "Clear filters (q: zzz-no-such-pr)",
    );
    // The summary still shows 25 analyzed and average 0.44.
    await expect(page.getByRole("definition")).toHaveText([
      "Baseline",
      "25",
      "0.44",
    ]);

    // 2. Replace the text with '#27' and click Apply.
    await pulls.applyFilters({ text: "#27" });
    await expect(pulls.page).toHaveURL(/q=%2327/);
    await expect(pulls.noMatch).toBeVisible();
    await expect(pulls.dataRows()).toHaveCount(0);

    // 3. Replace the text with 'demo/' and click Apply.
    await pulls.applyFilters({ text: "demo/" });
    await expect(pulls.page).toHaveURL(/q=demo%2F/);
    await expect(pulls.noMatch).toBeVisible();
    await expect(pulls.dataRows()).toHaveCount(0);
  });
});
