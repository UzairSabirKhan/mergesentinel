const { test, expect } = require("@playwright/test");

test("TC11 menu navigation, back, forward and reload keep the right page", async ({
  page,
}) => {
  await page.goto("/repositories");
  const menu = page.getByRole("navigation", { name: "Main" });

  await page.getByRole("link", { name: "UzairSabirKhan/httpx" }).click();
  await page.waitForURL(/\/pulls\?repo=/);
  await expect(page).toHaveTitle("Pull Requests · MergeSentinel");

  await menu.getByRole("link", { name: "Policy Validator" }).click();
  await expect(page).toHaveURL(/\/policy-validator\?repo=/); // the menu keeps the selected repository
  await expect(page).toHaveTitle("Policy Validator · MergeSentinel");

  await page.goBack();
  await expect(page).toHaveTitle("Pull Requests · MergeSentinel");
  await page.goForward();
  await expect(page).toHaveTitle("Policy Validator · MergeSentinel");
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Policy Validator",
  );
});
