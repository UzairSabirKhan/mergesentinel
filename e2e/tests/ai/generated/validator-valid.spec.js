// spec: specs/mergesentinel-plan.md (scenario 4.2)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("Valid drafts pass", async ({ validatorPage: v, data }) => {
    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Validate three lines: layers api and client, then deny client -> api.
    await v.validate(
      [
        'layer api = "httpx/_api.py"',
        'layer client = "httpx/_client.py"',
        "deny client -> api severity high",
      ].join("\n"),
    );
    await expect(v.passed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText());
    await expect(v.issues).toHaveCount(0);
    await expect(v.flaggedLines).toHaveCount(0);
    await expect(v.lineNumbers).toHaveText(["1", "2", "3"]);

    // Clear between drafts so the next assertions cannot pass on the old panel.
    await v.clearButton.click();
    await expect(v.passed).toBeHidden();
    await expect(v.summary).toHaveCount(0);

    // 2. Set File path to policies/extra.apl and validate a draft using a committed layer.
    await v.validate(
      ['layer extra = "httpx/_extra.py"', "deny extra -> client"].join("\n"),
      "policies/extra.apl",
    );
    await expect(v.filePath).toHaveValue("policies/extra.apl");
    await expect(v.passed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText());
    await expect(v.issues).toHaveCount(0);
    await expect(v.flaggedLines).toHaveCount(0);
    await expect(v.lineNumbers).toHaveText(["1", "2"]);

    await v.clearButton.click();
    await expect(v.passed).toBeHidden();
    await expect(v.summary).toHaveCount(0);

    // 3. Restore policies/architecture.apl and validate a package rule.
    await v.validate(
      [
        'layer api = "httpx/_api.py"',
        'deny api -> package "requests" severity low',
      ].join("\n"),
      "policies/architecture.apl",
    );
    await expect(v.filePath).toHaveValue("policies/architecture.apl");
    await expect(v.passed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText());
    await expect(v.issues).toHaveCount(0);
    await expect(v.flaggedLines).toHaveCount(0);
    await expect(v.lineNumbers).toHaveText(["1", "2"]);
  });
});
