// Network interception on the requests the browser really sends.
//
// The dashboard calls the API from the Next.js server, so page.route() never sees /api/* calls.
// What the browser does send are Server Action requests: a POST to the page's own URL with a
// "next-action" header, used by the Policy Validator and the search box. These tests spy on,
// delay, fail and abort those requests. Replacing their content with fake data is not done:
// the response is Next.js's internal format, not JSON, so a hand-written body would test the mock.
const { test, expect } = require("../../fixtures");

const isServerAction = (request) =>
  request.method() === "POST" && !!request.headers()["next-action"];

async function interceptServerActions(page, path, handler) {
  await page.route(
    (url) => url.pathname === path,
    async (route) => {
      if (!isServerAction(route.request())) return route.fallback();
      return handler(route);
    },
  );
}

test.describe("Policy Validator requests", () => {
  test.beforeEach(async ({ validatorPage, data }) => {
    await validatorPage.open(data.httpx.id);
  });

  test(
    "TC36 spy: validating sends one server request and shows its result",
    { tag: ["@regression", "@network"] },
    async ({ validatorPage: v, page }) => {
      const sent = page.waitForResponse((r) => isServerAction(r.request()));
      await v.validate('layer api = "httpx/_api.py"');
      const response = await sent;
      expect(response.status()).toBe(200);
      expect(response.request().postData()).toContain("httpx/_api.py"); // the draft travels in the request
      await expect(v.passed).toBeVisible();
    },
  );

  test(
    'TC37 delayed response: the button shows "Validating…" until the answer arrives',
    { tag: ["@regression", "@network"] },
    async ({ validatorPage: v, page }) => {
      await interceptServerActions(page, "/policy-validator", async (route) => {
        await new Promise((resolve) => setTimeout(resolve, 1500));
        await route.continue();
      });
      await v.validate('layer api = "httpx/_api.py"');
      await expect(
        page.getByRole("button", { name: "Validating…" }),
      ).toBeDisabled();
      await expect(v.passed).toBeVisible();
      await expect(
        page.getByRole("button", { name: "Validate", exact: true }),
      ).toBeEnabled();
    },
  );

  test(
    "TC38 server error: an HTTP 500 shows an error message, not a result",
    { tag: ["@negative", "@network"] },
    async ({ validatorPage: v, page }) => {
      await interceptServerActions(page, "/policy-validator", (route) =>
        route.fulfill({
          status: 500,
          contentType: "text/plain",
          body: "Internal Server Error",
        }),
      );
      await v.validate('layer api = "httpx/_api.py"');
      await expect(v.error).toBeVisible();
      await expect(v.passed).toBeHidden();
      await expect(v.failed).toBeHidden();
    },
  );

  test(
    "TC39 network failure: an aborted request shows an error message",
    { tag: ["@negative", "@network"] },
    async ({ validatorPage: v, page }) => {
      await interceptServerActions(page, "/policy-validator", (route) =>
        route.abort("internetdisconnected"),
      );
      await v.validate('layer api = "httpx/_api.py"');
      await expect(v.error).toBeVisible();
      await expect(v.passed).toBeHidden();
    },
  );
});

test(
  "TC40 search survives a network failure without breaking the page (DEF-02)",
  { tag: ["@negative", "@network", "@defect"] },
  async ({ repositoriesPage, page }) => {
    // Known defect DEF-02: the search box has no error handling, so a failed request crashes the
    // page ("This page couldn't load"). Expected failure until fixed; then it reports as passed.
    test.fail(true, "DEF-02: a failed search request crashes the page");
    await repositoriesPage.open();
    await interceptServerActions(page, "/repositories", (route) =>
      route.abort("internetdisconnected"),
    );
    const failed = page.waitForEvent("requestfailed", (r) => isServerAction(r));
    await repositoriesPage.topBar.search("httpx");
    await failed;
    // Asserting that something did NOT happen: give a crash half a second to appear first.
    await page.waitForTimeout(500);
    await expect(repositoriesPage.heading).toHaveText("Repositories");
    await expect(repositoriesPage.topBar.searchBox).toBeVisible();
    await expect(
      page.getByText(/Application error|Unhandled Runtime Error/),
    ).toHaveCount(0);
  },
);
