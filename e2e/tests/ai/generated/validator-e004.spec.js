// spec: specs/mergesentinel-plan.md (scenario 4.7)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("E004 duplicate layer", async ({ validatorPage: v, data }) => {
    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Validate a draft that declares layer 'api' twice.
    await v.validate(
      [
        'layer api = "httpx/_api.py"',
        'layer api = "httpx/_client.py"',
      ].join("\n"),
    );
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([
      "E004 policies/architecture.apl:2 duplicate layer 'api' (also declared in policies/architecture.apl:1)",
    ]);
    await expect(v.lineNumbers).toHaveCount(2);
    await expect(v.flaggedLines).toHaveText(["2"]);

    // Clear between drafts so the next assertions cannot pass on the old panel.
    await v.clearButton.click();
    await expect(v.failed).toBeHidden();
    await expect(v.issues).toHaveCount(0);

    // 2. Set File path to policies/extra.apl and validate a layer the committed file declares.
    await v.validate('layer client = "httpx/other.py"', "policies/extra.apl");
    await expect(v.filePath).toHaveValue("policies/extra.apl");
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([
      "E004 policies/extra.apl:1 duplicate layer 'client' (also declared in policies/architecture.apl:3)",
    ]);
    await expect(v.lineNumbers).toHaveCount(1);
    await expect(v.flaggedLines).toHaveText(["1"]);
  });
});
