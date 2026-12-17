// Main menu, repository selector and browser navigation (FR2.1, FR2.2).
const { test, expect } = require("../../fixtures");
const { SideMenu } = require("../../pages/components");
const { BasePage } = require("../../pages/BasePage");

const PLACEHOLDERS = [
  ["Health", "/health"],
  ["Architecture", "/architecture"],
  ["Team Quality", "/team-quality"],
  ["Model", "/model"],
  ["Configuration", "/configuration"],
];

test(
  "TC11 menu navigation, back, forward and reload keep the right page and repository",
  { tag: "@smoke" },
  async ({ repositoriesPage, pullRequestsPage, validatorPage, data }) => {
    await repositoriesPage.open();
    await repositoriesPage.openRepository(data.httpx.fullName);
    await pullRequestsPage.page.waitForURL(/\/pulls\?repo=/);
    await expect(pullRequestsPage.page).toHaveTitle(
      BasePage.titleOf("Pull Requests"),
    );

    await pullRequestsPage.menu.open("Policy Validator");
    await expect(validatorPage.page).toHaveURL(
      new RegExp(`/policy-validator\\?repo=${data.httpx.id}$`),
    );
    await expect(validatorPage.page).toHaveTitle(
      BasePage.titleOf("Policy Validator"),
    );

    await validatorPage.page.goBack();
    await expect(pullRequestsPage.page).toHaveTitle(
      BasePage.titleOf("Pull Requests"),
    );
    await pullRequestsPage.page.goForward();
    await expect(validatorPage.page).toHaveTitle(
      BasePage.titleOf("Policy Validator"),
    );
    await validatorPage.page.reload();
    await expect(validatorPage.heading).toContainText("Policy Validator");
  },
);

test(
  "TC31 the menu lists every entry on every signed-in screen",
  { tag: "@regression" },
  async ({ repositoriesPage }) => {
    await repositoriesPage.open();
    for (const entry of SideMenu.ENTRIES) {
      await expect(repositoriesPage.menu.link(entry)).toBeVisible();
    }
    await expect(repositoriesPage.menu.activeLink()).toHaveText("Repositories");
  },
);

test.describe("Screens outside the demo release", () => {
  for (const [name, path] of PLACEHOLDERS) {
    test(
      `TC32 menu entry: ${name}`,
      { tag: "@regression" },
      async ({ repositoriesPage, page }) => {
        await repositoriesPage.open();
        await repositoriesPage.menu.open(name);
        await expect(page).toHaveURL(new RegExp(`${path}(\\?|$)`));
        await expect(page).toHaveTitle(BasePage.titleOf(name));
        await expect(
          page.getByText("This screen is not part of the demo release."),
        ).toBeVisible();
        await expect(repositoriesPage.menu.activeLink()).toHaveText(name);
      },
    );
  }
});

test(
  "TC33 the repository selector switches repository and is remembered",
  { tag: "@regression" },
  async ({ pullRequestsPage, page, data }) => {
    await pullRequestsPage.open(data.httpx.id);
    await pullRequestsPage.topBar.selectRepository(data.expressLite.fullName);
    await expect(page).toHaveURL(new RegExp(`repo=${data.expressLite.id}`));
    await expect(pullRequestsPage.heading).toContainText(
      data.expressLite.fullName,
    );

    await page.goto("/pulls"); // no ?repo=: the cookie decides
    await expect(pullRequestsPage.heading).toContainText(
      data.expressLite.fullName,
    );
  },
);

test(
  "TC34 an unknown address shows the not-found page",
  { tag: "@negative" },
  async ({ page }) => {
    await page.goto("/no-such-screen");
    await expect(page.getByText("This page could not be found")).toBeVisible();
  },
);
