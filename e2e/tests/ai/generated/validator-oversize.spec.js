// spec: specs/mergesentinel-plan.md (scenario 4.11)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("Draft over 256 KiB is rejected", async ({
    validatorPage: v,
    data,
  }) => {
    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Fill 'Policy text' with '# ' followed by 262144 letters 'a', and click Validate.
    await v.validate(`# ${"a".repeat(262144)}`);
    // Only the presence of the alert: the HTTP 500 behind it is covered by scenario 5.8.
    await expect(v.error).toBeVisible();
    await expect(v.passed).toBeHidden();
    await expect(v.failed).toBeHidden();

    // 2. Click Clear.
    await v.clearButton.click();
    await expect(v.error).toHaveCount(0);
    await expect(v.editor).toHaveValue("");
  });
});
