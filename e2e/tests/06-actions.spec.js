const { test, expect } = require("@playwright/test");

const REPO_ID = process.env.MS_REPO_ID ?? "a524355f9d5f4fffbb574a536fbdf6c6";

test.beforeEach(async ({ page }) => {
  await page.goto(`/pulls?repo=${REPO_ID}`);
});

test("TC06 text filter narrows the list (fill + Enter)", async ({ page }) => {
  const filter = page.getByPlaceholder("Title or author");
  await filter.fill("zzz-no-such-pr");
  await filter.press("Enter");
  await expect(page).toHaveURL(/q=zzz-no-such-pr/);
  await expect(page.getByText("No pull requests match.")).toBeVisible();
  await expect(page.getByRole("link", { name: /Clear filters/ })).toContainText(
    "q: zzz-no-such-pr",
  );
});

test("TC07 risk band filter keeps PR #1 for Low and drops it for Critical (selectOption + click)", async ({
  page,
}) => {
  const pr1 = page
    .getByRole("row")
    .filter({ hasText: "demo/transport-shortcut" });

  await page.getByLabel("Risk band").selectOption("low");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/band=low/);
  await expect(pr1).toBeVisible();

  await page.getByLabel("Risk band").selectOption({ label: "Critical" });
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(pr1).toHaveCount(0);

  await page.getByRole("link", { name: /Clear filters/ }).click();
  await expect(page).not.toHaveURL(/band=/);
  await expect(pr1).toBeVisible();
});

test("TC08 Ctrl+K moves focus to the search box (keyboard)", async ({
  page,
}) => {
  await page.keyboard.press("Control+k");
  await expect(
    page.getByLabel("Search pull requests and repositories"),
  ).toBeFocused();
});
