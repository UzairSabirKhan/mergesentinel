// spec: specs/mergesentinel-plan.md (scenario 4.6)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("E003 undeclared layer", async ({ validatorPage: v, data }) => {
    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Validate a rule that denies the undeclared layer 'nowhere'.
    await v.validate(
      [
        'layer api = "httpx/_api.py"',
        "deny api -> nowhere severity high",
      ].join("\n"),
    );
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([
      "E003 policies/architecture.apl:2 undeclared layer 'nowhere'",
    ]);
    await expect(v.lineNumbers).toHaveCount(2);
    await expect(v.flaggedLines).toHaveText(["2"]);

    // Clear between drafts so the next assertions cannot pass on the old panel.
    await v.clearButton.click();
    await expect(v.failed).toBeHidden();
    await expect(v.issues).toHaveCount(0);

    // 2. Validate a rule with two undeclared layers: only one issue is reported.
    await v.validate("deny ghost -> phantom");
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([
      "E003 policies/architecture.apl:1 undeclared layer 'ghost'",
    ]);
    await expect(v.lineNumbers).toHaveCount(1);
    await expect(v.flaggedLines).toHaveText(["1"]);

    await v.clearButton.click();
    await expect(v.failed).toBeHidden();
    await expect(v.issues).toHaveCount(0);

    // 3. Set File path to policies/extra.apl and validate a rule that denies 'cache'.
    await v.validate("deny client -> cache", "policies/extra.apl");
    await expect(v.filePath).toHaveValue("policies/extra.apl");
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([
      "E003 policies/extra.apl:1 undeclared layer 'cache'",
    ]);
    await expect(v.lineNumbers).toHaveCount(1);
    await expect(v.flaggedLines).toHaveText(["1"]);
  });
});
