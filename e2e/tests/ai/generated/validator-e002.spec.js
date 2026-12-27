// spec: specs/mergesentinel-plan.md (scenario 4.5)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("E002 conflicting allow and deny", async ({
    validatorPage: v,
    data,
  }) => {
    const layers = [
      'layer api = "httpx/_api.py"',
      'layer client = "httpx/_client.py"',
    ];
    const allow = "allow client -> api";
    const deny = "deny client -> api severity high";
    const conflict =
      "E002 policies/architecture.apl:4 conflicting rules — allow and deny both declared for client -> api (see line 3)";

    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Validate two layers, then an allow rule and a deny rule for the same pair.
    await v.validate([...layers, allow, deny].join("\n"));
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([conflict]);
    await expect(v.lineNumbers).toHaveCount(4);
    await expect(v.flaggedLines).toHaveText(["4"]);

    // Step 2 shows the same message, so clear the old panel first.
    await v.clearButton.click();
    await expect(v.failed).toBeHidden();
    await expect(v.issues).toHaveCount(0);

    // 2. Swap lines 3 and 4 and click Validate.
    await v.validate([...layers, deny, allow].join("\n"));
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([conflict]);
    await expect(v.lineNumbers).toHaveCount(4);
    await expect(v.flaggedLines).toHaveText(["4"]);

    await v.clearButton.click();
    await expect(v.failed).toBeHidden();
    await expect(v.issues).toHaveCount(0);

    // 3. Set File path to policies/extra.apl and validate an allow that conflicts with the committed file.
    await v.validate("allow transports -> client", "policies/extra.apl");
    await expect(v.filePath).toHaveValue("policies/extra.apl");
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText({ semantic: 1 }));
    await expect(v.issues).toHaveText([
      "E002 policies/extra.apl:1 conflicting rules — allow and deny both declared for transports -> client (see policies/architecture.apl:5)",
    ]);
    await expect(v.lineNumbers).toHaveCount(1);
    await expect(v.flaggedLines).toHaveText(["1"]);
  });
});
