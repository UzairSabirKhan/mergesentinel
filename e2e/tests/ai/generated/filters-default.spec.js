// spec: specs/mergesentinel-plan.md (scenario 1.1)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request filters", () => {
  test("Unfiltered list shows summary and newest first", async ({
    page,
    httpxPulls: pulls,
  }) => {
    // 1. Open LIST (done by the httpxPulls fixture).
    await expect(pulls.heading).toHaveText(
      "Pull Requests UzairSabirKhan/httpx",
    );
    await expect(page.getByRole("term")).toHaveText([
      "Model",
      "Analyzed pull requests",
      "Average risk",
    ]);
    await expect(page.getByRole("definition")).toHaveText([
      "Baseline",
      "25",
      "0.44",
    ]);

    // 20 data rows, #27 first and #8 last.
    const numbers = Array.from({ length: 20 }, (_, i) => `#${27 - i}`);
    await expect(pulls.dataRows().getByText(/^#\d+$/)).toHaveText(numbers);

    await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
    await expect(pulls.nextPage).toBeVisible();
    await expect(pulls.previousPage).toHaveCount(0);

    await expect(pulls.textFilter).toHaveValue("");
    await expect(pulls.bandFilter.locator("option:checked")).toHaveText(
      "Any risk band",
    );
    await expect(pulls.statusFilter.locator("option:checked")).toHaveText(
      "Any status",
    );
    await expect(pulls.qualityFilter.locator("option:checked")).toHaveText(
      "Any quality",
    );
    await expect(pulls.sort.locator("option:checked")).toHaveText(
      "Newest first",
    );

    await expect(pulls.clearFilters).toHaveCount(0);
  });
});
