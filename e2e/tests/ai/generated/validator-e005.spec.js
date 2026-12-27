// spec: specs/mergesentinel-plan.md (scenario 4.8)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("E005 layer denies itself", async ({ validatorPage: v, data }) => {
    const layer = 'layer api = "httpx/_api.py"';
    const selfDeny =
      "E005 policies/architecture.apl:2 layer 'api' cannot deny itself: dependencies inside a layer are always allowed";

    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Validate a layer and a rule that denies it itself.
    await v.validate([layer, "deny api -> api severity high"].join("\n"));
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([selfDeny]);
    await expect(v.lineNumbers).toHaveCount(2);
    await expect(v.flaggedLines).toHaveText(["2"]);

    // Step 2 shows the same message, so clear the old panel first.
    await v.clearButton.click();
    await expect(v.failed).toBeHidden();
    await expect(v.issues).toHaveCount(0);

    // 2. Replace line 2 with 'deny api ->> api' and click Validate.
    await v.validate([layer, "deny api ->> api"].join("\n"));
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([selfDeny]);
    await expect(v.lineNumbers).toHaveCount(2);
    await expect(v.flaggedLines).toHaveText(["2"]);
  });
});
