// spec: specs/mergesentinel-plan.md (scenario 4.3)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("Empty and comment-only drafts pass", async ({
    validatorPage: v,
    data,
  }) => {
    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Open VALIDATOR and click Validate without typing.
    await v.validateButton.click();
    await expect(v.passed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText());
    await expect(v.issues).toHaveCount(0);
    await expect(v.flaggedLines).toHaveCount(0);
    await expect(v.lineNumbers).toHaveText(["1"]);

    // Clear so the next assertions cannot pass on the old panel.
    await v.clearButton.click();
    await expect(v.passed).toBeHidden();
    await expect(v.summary).toHaveCount(0);

    // 2. Validate three spaces, an empty line and a comment.
    await v.validate(["   ", "", "# only a comment"].join("\n"));
    await expect(v.passed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText());
    await expect(v.issues).toHaveCount(0);
    await expect(v.flaggedLines).toHaveCount(0);
    await expect(v.lineNumbers).toHaveText(["1", "2", "3"]);
  });
});
