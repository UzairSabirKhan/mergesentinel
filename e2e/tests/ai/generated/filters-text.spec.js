// spec: specs/mergesentinel-plan.md (scenario 1.5)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Text filter matches title and author, ignoring case and outer spaces", async ({
    httpxPulls: pulls,
  }) => {
    const rowNumbers = pulls.dataRows().getByText(/^#\d+$/);

    // 1. On LIST type 'transport' in 'Title or author' and press Enter.
    await pulls.textFilter.fill("transport");
    await pulls.textFilter.press("Enter");
    await expect(pulls.page).toHaveURL(/q=transport/);
    await expect(rowNumbers).toHaveText(["#4", "#1"]);
    await expect(pulls.clearFilters).toHaveText("Clear filters (q: transport)");

    // 2. Replace the text with '  TRANSPORT ' and click Apply.
    await pulls.applyFilters({ text: "  TRANSPORT " });
    await expect(pulls.page).toHaveURL(/q=\+\+TRANSPORT\+/);
    await expect(rowNumbers).toHaveText(["#4", "#1"]);

    // 3. Replace with 'momin-ahmad' and click Apply.
    await pulls.applyFilters({ text: "momin-ahmad" });
    await expect(pulls.page).toHaveURL(/q=momin-ahmad/);
    await expect(pulls.summaryLine(14, 1, 1)).toBeVisible();
    await expect(rowNumbers).toHaveText(
      [27, 25, 23, 21, 19, 17, 15, 13, 11, 9, 7, 5, 4, 2].map((n) => `#${n}`),
    );
  });
});
