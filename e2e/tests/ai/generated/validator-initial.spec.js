// spec: specs/mergesentinel-plan.md (scenario 4.1)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("Initial state", async ({ validatorPage: v, data }) => {
    // 1. Open VALIDATOR.
    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");
    await expect(v.heading).toHaveText("Policy Validator UzairSabirKhan/httpx");
    await expect(
      v.page.getByText(
        "Checks a policy draft together with the other policy files on master. Nothing is saved; policies take effect only when committed.",
      ),
    ).toBeVisible();
    await expect(v.editor).toHaveValue("");
    await expect(v.lineNumbers).toHaveText(["1"]);
    await expect(v.flaggedLines).toHaveCount(0);
    // A three-line example policy.
    await expect(v.editor).toHaveAttribute(
      "placeholder",
      /^layer [^\n]+\nlayer [^\n]+\ndeny [^\n]+$/,
    );
    await expect(v.validateButton).toHaveText("Validate");
    await expect(v.validateButton).toBeEnabled();
    await expect(v.clearButton).toBeVisible();
    await expect(v.passed).toBeHidden();
    await expect(v.failed).toBeHidden();
    await expect(v.summary).toHaveCount(0);
    await expect(v.issues).toHaveCount(0);
    await expect(v.error).toHaveCount(0);
  });
});
