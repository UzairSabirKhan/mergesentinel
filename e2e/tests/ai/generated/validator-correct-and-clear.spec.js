// spec: specs/mergesentinel-plan.md (scenario 4.10)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("Correcting a draft and using Clear", async ({
    validatorPage: v,
    data,
  }) => {
    const layer = 'layer api = "httpx/_api.py"';
    const typo =
      "E001 policies/architecture.apl:2 expected 'layer', 'allow' or 'deny', found 'layr'";

    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Validate a draft with a typo on line 2.
    await v.validate([layer, "layr x"].join("\n"));
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ syntax: 1 }));
    await expect(v.issues).toHaveText([typo]);
    await expect(v.lineNumbers).toHaveCount(2);
    await expect(v.flaggedLines).toHaveText(["2"]);

    // 2. Delete line 2 without clicking Validate: the old result panel stays.
    await v.editor.fill(layer);
    await expect(v.lineNumbers).toHaveText(["1"]);
    await expect(v.flaggedLines).toHaveCount(0);
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ syntax: 1 }));
    await expect(v.issues).toHaveText([typo]);

    // 3. Click Validate.
    const validation = v.page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/policy-validator",
    );
    await v.validateButton.click();
    await validation;
    await expect(v.passed).toBeVisible();
    await expect(v.failed).toBeHidden();
    await expect(v.summary).toHaveText(v.summaryText());
    await expect(v.issues).toHaveCount(0);
    await expect(v.flaggedLines).toHaveCount(0);

    // 4. Set File path to policies/extra.apl, then click Clear.
    await v.filePath.fill("policies/extra.apl");
    await v.clearButton.click();
    await expect(v.editor).toHaveValue("");
    await expect(v.lineNumbers).toHaveText(["1"]);
    await expect(v.passed).toBeHidden();
    await expect(v.failed).toBeHidden();
    await expect(v.summary).toHaveCount(0);
    await expect(v.issues).toHaveCount(0);
    await expect(v.filePath).toHaveValue("policies/extra.apl");

    // 5. Reload the page.
    await v.page.reload();
    await expect(v.filePath).toHaveValue("policies/architecture.apl");
    await expect(v.editor).toHaveValue("");
    await expect(v.lineNumbers).toHaveText(["1"]);
    await expect(v.passed).toBeHidden();
    await expect(v.failed).toBeHidden();
  });
});
