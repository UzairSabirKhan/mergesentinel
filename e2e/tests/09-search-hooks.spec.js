const { test, expect } = require("@playwright/test");

test.describe("Global search (FR2.3)", () => {
  test.beforeAll(() => console.log("Search suite starts"));

  test.beforeEach(async ({ page }) => {
    await page.goto("/repositories");
    await page.keyboard.press("Control+k"); // focus the search box (shown working in TC08)
  });

  test(
    "TC12 finds PR #1 by number",
    { tag: ["@smoke", "@regression"] },
    async ({ page }) => {
      await page.keyboard.type("#1");
      const hit = page.getByRole("link", {
        name: /#1 Reuse the client's default sentinel/,
      });
      await expect(hit).toBeVisible();
      await hit.click();
      await expect(page).toHaveURL(/\/pulls\/[^/?]+$/); // the report page of that PR
    },
  );

  test(
    "TC13 finds the repository by name",
    { tag: "@regression" },
    async ({ page }) => {
      await page.keyboard.type("httpx");
      await expect(
        page.getByRole("link", { name: "UzairSabirKhan/httpx" }).last(),
      ).toBeVisible();
    },
  );

  test(
    'TC14 unknown text shows "No matches", Escape clears it',
    { tag: "@negative" },
    async ({ page }) => {
      const box = page.getByLabel("Search pull requests and repositories");
      await page.keyboard.type("zzz-no-such-thing");
      await expect(page.getByText("No matches")).toBeVisible();
      await box.press("Escape");
      await expect(box).toHaveValue("");
      await expect(page.getByText("No matches")).not.toBeVisible();
    },
  );

  test.afterEach(async ({ page }, testInfo) => {
    await page.screenshot({ path: testInfo.outputPath("finish.png") });
  });

  test.afterAll(() => console.log("Search suite ends"));
});
