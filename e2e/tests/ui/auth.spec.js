// Authentication and session management (FR15.9 as assumed, M1).
const { clerk, clerkSetup } = require("@clerk/testing/playwright");
const { test, expect } = require("../../fixtures");
const { SignInPage } = require("../../pages/SignInPage");
const { RepositoriesPage } = require("../../pages/RepositoriesPage");

test.describe("Signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test(
    "TC01 signed-out visitor is sent to sign-in",
    { tag: "@smoke" },
    async ({ page, signInPage }) => {
      await page.goto("/repositories");
      await expect(page).toHaveURL(/\/sign-in/);
      await expect(page).toHaveTitle(SignInPage.TITLE);
      await expect(signInPage.heading).toBeVisible();
    },
  );

  test(
    "TC16 sign-in page explains GitHub sign-in",
    { tag: "@regression" },
    async ({ signInPage }) => {
      await signInPage.open();
      await expect(signInPage.intro).toBeVisible();
      await expect(signInPage.githubButton).toBeVisible();
    },
  );
});

test.describe("Signed in", () => {
  test(
    "TC17 the saved session opens a protected page in a new browser context",
    { tag: "@regression" },
    async ({ browser }) => {
      const { baseURL } = test.info().project.use; // hand-made contexts do not inherit it
      const context = await browser.newContext({
        baseURL,
        storageState: "playwright/.auth/user.json",
      });
      try {
        const repositories = new RepositoriesPage(await context.newPage());
        await repositories.open();
        await expect(repositories.page).toHaveURL(/\/repositories$/);
        await expect(repositories.heading).toHaveText("Repositories");
      } finally {
        await context.close();
      }
    },
  );

  // Signs in a separate session, so signing out does not end the shared one other tests use.
  test(
    "TC18 signing out ends the session and protects the dashboard again",
    { tag: "@regression" },
    async ({ browser }) => {
      await clerkSetup();
      const { baseURL } = test.info().project.use;
      const context = await browser.newContext({
        baseURL,
        storageState: { cookies: [], origins: [] },
      });
      try {
        const page = await context.newPage();
        await page.goto("/sign-in");
        await clerk.signIn({
          page,
          emailAddress: process.env.E2E_CLERK_USER_EMAIL,
        });
        // After sign-in, Clerk may still be redirecting the page; in Firefox that aborts a goto
        // started at the same moment (NS_BINDING_ABORTED). Retry the visit until it lands.
        await expect(async () => {
          await page.goto("/repositories");
          await expect(page.getByRole("heading", { level: 1 })).toHaveText(
            "Repositories",
            { timeout: 2_000 },
          );
        }).toPass({ timeout: 15_000 });

        // Signing out navigates the page too, so the same race applies here.
        await clerk.signOut({ page });
        await expect(async () => {
          await page.goto("/repositories");
          await expect(page).toHaveURL(/\/sign-in/, { timeout: 2_000 });
        }).toPass({ timeout: 15_000 });
      } finally {
        await context.close();
      }
    },
  );
});
