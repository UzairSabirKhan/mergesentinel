const { test, expect } = require("@playwright/test");

const REPO_ID = process.env.MS_REPO_ID ?? "a524355f9d5f4fffbb574a536fbdf6c6";

test("TC05 pull request list controls are found by several locator strategies", async ({
  page,
}) => {
  await page.goto(`/pulls?repo=${REPO_ID}`);

  // Role: heading and the active menu entry
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Pull Requests",
  );
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(
    menu.getByRole("link", { name: "Pull Requests" }),
  ).toHaveAttribute("aria-current", "page");

  // Placeholder and label
  await expect(page.getByPlaceholder("Title or author")).toBeVisible();
  await expect(page.getByLabel("Risk band")).toBeVisible();
  await expect(
    page.getByLabel("Search pull requests and repositories"),
  ).toBeVisible();

  // Role with name: the Apply button
  await expect(page.getByRole("button", { name: "Apply" })).toBeEnabled();

  // Table row narrowed with filter(), then a cell inside it
  const pr1 = page
    .getByRole("row")
    .filter({ hasText: "demo/transport-shortcut" });
  await expect(pr1).toHaveCount(1);
  await expect(pr1).toContainText("0.01");
  await expect(pr1).toContainText("Low");
  await expect(pr1).toContainText("Analyzed");

  // CSS and XPath, for comparison only: both break if markup or classes change
  await expect(page.locator('select[name="sort"]')).toHaveValue("newest");
  await expect(page.locator('//th[text()="Risk"]')).toBeVisible();

  // first(): the header row is always the first row
  await expect(page.getByRole("row").first()).toContainText("Pull request");
});
