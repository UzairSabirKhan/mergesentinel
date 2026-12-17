const { test, expect } = require("@playwright/test");

const REPO_ID = process.env.MS_REPO_ID ?? "a524355f9d5f4fffbb574a536fbdf6c6";

// The policy committed to the httpx fork, so validating it unchanged must pass.
const VALID = [
  'layer api        = "httpx/_api.py"',
  'layer client     = "httpx/_client.py"',
  'layer transports = "httpx/_transports/**"',
  "deny transports -> client severity high",
  "deny transports -> api severity critical",
].join("\n");

// Line 3 is a syntax error (misspelt keyword).
const INVALID = [
  'layer api = "httpx/_api.py"',
  "deny api -> api severity high",
  "layr x",
].join("\n");

test.beforeEach(async ({ page }) => {
  await page.goto(`/policy-validator?repo=${REPO_ID}`);
  await expect(page.getByLabel("File path")).toHaveValue(
    "policies/architecture.apl",
  );
});

test("TC09 a valid draft passes with zero issues of every type", async ({
  page,
}) => {
  await page.getByLabel("Policy text").fill(VALID);
  await page.getByRole("button", { name: "Validate" }).click();

  await expect(page.getByText("Validation passed")).toBeVisible();
  await expect(
    page.getByText(
      /Syntax errors: 0 · Semantic errors: 0 · Configuration errors: 0 · Warnings: 0/,
    ),
  ).toBeVisible();
  await expect(page.locator("ol[aria-hidden] li.bg-red-100")).toHaveCount(0); // no line highlighted
});

test("TC10 an invalid draft fails, flags line 3, and Clear resets everything", async ({
  page,
}) => {
  const editor = page.getByLabel("Policy text");
  const gutter = page.locator("ol[aria-hidden] li"); // line numbers

  await editor.fill(INVALID);
  await expect(gutter).toHaveCount(3);
  await page.getByRole("button", { name: "Validate" }).click();

  await expect(page.getByText("Validation failed")).toBeVisible();
  await expect(page.getByText(/Syntax errors: [1-9]/)).toBeVisible();
  await expect(gutter.nth(2)).toHaveClass(/bg-red-100/); // line 3 highlighted
  await expect(
    page.getByText(/E\d{3} policies\/architecture\.apl:3/),
  ).toBeVisible();

  await page.getByRole("button", { name: "Clear" }).click();
  await expect(editor).toHaveValue("");
  await expect(page.getByText("Validation failed")).not.toBeVisible();
  await expect(gutter).toHaveCount(1);
});
