// spec: specs/mergesentinel-plan.md (scenario 3.7)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request report", () => {
  test("Nonexistent and other-tenant reports are not found", async ({
    reportPage,
  }) => {
    const { page } = reportPage;
    const main = page.getByRole("main");
    // The HTTP status is not asserted: it is wrong today (scenario 5.7).
    const expectNotFound = async (id) => {
      await reportPage.open(id);
      await expect(page).toHaveURL(new RegExp(`/pulls/${id}$`));
      await expect(
        main.getByRole("heading", { name: "404", exact: true }),
      ).toBeVisible();
      await expect(
        main.getByRole("heading", { name: "This page could not be found." }),
      ).toBeVisible();
      await expect(reportPage.topBar.logo).toBeVisible();
      await expect(reportPage.menu.root).toBeVisible();
    };

    // 1. Open `/pulls/not-a-real-id`.
    await expectNotFound("not-a-real-id");

    // 2. Open `/pulls/e2e000000000000000000000000p9999`.
    await expectNotFound("e2e000000000000000000000000p9999");

    // 3. Open `/pulls/e2e000000000000000000000000p0201` (other tenant).
    await expectNotFound("e2e000000000000000000000000p0201");
    await expect(main).not.toContainText("Rotate the secret service keys");
    await expect(main).not.toContainText(/\beve\b/);
  });
});
