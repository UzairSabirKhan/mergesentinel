const path = require("path");
const { test: setup, expect } = require("@playwright/test");
const { clerk, clerkSetup } = require("@clerk/testing/playwright");

setup.describe.configure({ mode: "serial" });

const authFile = path.join(__dirname, "../playwright/.auth/user.json");

setup("configure Clerk testing", async () => {
  await clerkSetup();
});

setup("sign in and save the session", async ({ page }) => {
  await page.goto("/sign-in"); // a public page that loads Clerk
  await clerk.signIn({ page, emailAddress: process.env.E2E_CLERK_USER_EMAIL });

  // The API's tenant is the session's active organization, so make it the onboarded org.
  await page.evaluate(async (org) => {
    await window.Clerk.setActive({ organization: org });
  }, process.env.E2E_ORG_ID);

  await page.goto("/repositories");
  await expect(
    page.getByRole("heading", { name: "Repositories", level: 1 }),
  ).toBeVisible();
  await page.context().storageState({ path: authFile });
});
