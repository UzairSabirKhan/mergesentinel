import { test, expect } from "@playwright/test";

test.use({
  storageState: "playwright/.auth/user.json",
});

test("test", async ({ page }) => {
  await page.goto("http://localhost:3000/repositories");
  await page.getByRole("link", { name: "UzairSabirKhan/httpx" }).click();
  await page.getByLabel("Risk band").selectOption("low");
  await page.getByRole("button", { name: "Apply" }).click();
  await page
    .getByRole("link", { name: "#1 Reuse the client's default" })
    .click();
  await expect(page.getByText("0.01")).toBeVisible();
  await expect(page.getByRole("article")).toContainText(
    "deny:transports->client",
  );
});
