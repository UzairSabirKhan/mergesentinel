const { test, expect } = require("@playwright/test");

test("TC04 signed-in member sees the onboarded repository @smoke", async ({
  page,
}) => {
  await page.goto("/repositories");
  await expect(page).toHaveTitle("Repositories · MergeSentinel");
  const row = page.getByRole("row").filter({ hasText: "UzairSabirKhan/httpx" });
  await expect(
    row.getByRole("link", { name: "UzairSabirKhan/httpx" }),
  ).toBeVisible();
  await expect(row).toContainText("Baseline"); // httpx kept the baseline model (8 validation positives < 10)
});
