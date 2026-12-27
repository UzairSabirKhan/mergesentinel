// spec: specs/mergesentinel-plan.md (scenario 5.8)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "An oversized draft should not cause a server error",
    { tag: "@defect" },
    async ({ validatorPage: v, data }) => {
      await v.open(data.httpx.id);
      await expect(v.filePath).toHaveValue("policies/architecture.apl");

      // 1. Open VALIDATOR, fill 'Policy text' with '# ' followed by 262144 letters 'a', start
      //    waiting for the POST response to `/policy-validator`, and click Validate.
      await v.editor.fill(`# ${"a".repeat(262144)}`);
      const validation = v.page.waitForResponse(
        (response) =>
          response.request().method() === "POST" &&
          new URL(response.url()).pathname === "/policy-validator",
      );
      await v.validateButton.click();
      const response = await validation;
      await expect(v.error).toBeVisible();

      test.fail(
        true,
        "The POST returns HTTP 500 for an oversized draft, although the API answers 413",
      );
      expect(response.status()).toBeLessThan(500);
      // A production build also replaces the alert text today.
      await expect(v.error).toHaveText("policy text is larger than 256 KiB");
    },
  );
});
