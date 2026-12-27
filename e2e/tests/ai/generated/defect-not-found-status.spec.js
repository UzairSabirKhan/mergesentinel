// spec: specs/mergesentinel-plan.md (scenario 5.7)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "A missing report should return HTTP 404",
    { tag: "@defect" },
    async ({ page }) => {
      // 1. Open `/pulls/e2e000000000000000000000000p9999` and keep the navigation response.
      const response = await page.goto("/pulls/e2e000000000000000000000000p9999");
      await expect(
        page.getByRole("main").getByText("This page could not be found."),
      ).toBeVisible();

      test.fail(
        true,
        "The not-found page returns HTTP 200: loading.tsx starts streaming before notFound() runs",
      );
      expect(response.status()).toBe(404);
    },
  );
});
