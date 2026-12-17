const { test, expect } = require("@playwright/test");

test(
  "TC15 PR #1 report shows Low risk and the transports->client violation (recorded, reviewed)",
  { tag: "@regression" },
  async ({ page }) => {
    await page.goto("/repositories");
    await page.getByRole("link", { name: "UzairSabirKhan/httpx" }).click();
    await expect(page).toHaveURL(/\/pulls\?repo=/);

    await page.getByLabel("Risk band").selectOption("low");
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page).toHaveURL(/band=low/);

    await page
      .getByRole("link", { name: /^#1 Reuse the client's default sentinel/ })
      .click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText("#1");

    // Scope each check to its card, found by the card's own heading.
    const card = (name) =>
      page
        .locator("section")
        .filter({ has: page.getByRole("heading", { name, exact: true }) });

    const risk = card("Risk");
    await expect(risk).toContainText("0.01");
    await expect(risk).toContainText("Low");

    const violations = page
      .locator("section")
      .filter({ has: page.getByRole("heading", { name: /^New violations/ }) });
    await expect(violations.getByRole("heading")).toHaveText(
      "New violations (3)",
    );
    const deny = violations
      .getByRole("listitem")
      .filter({ hasText: "deny:transports->client" });
    await expect(deny).toContainText("High");
  },
);
