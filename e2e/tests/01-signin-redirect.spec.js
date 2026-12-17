const { test, expect } = require("@playwright/test");

test.use({ storageState: { cookies: [], origins: [] } });   // this file tests the signed-out case

test("TC01 signed-out visitor is sent to sign-in @smoke", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/sign-in/);
  await expect(page).toHaveTitle("Sign in · MergeSentinel");
  await expect(
    page.getByRole("heading", { name: "MergeSentinel", exact: true }),
  ).toBeVisible();
});
