// spec: specs/mergesentinel-plan.md (scenario 4.9)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("Several errors are all reported in line order", async ({
    validatorPage: v,
    data,
  }) => {
    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    // 1. Validate eight lines with a duplicate, a conflict, an undeclared layer, a self-deny and a typo.
    await v.validate(
      [
        'layer api = "httpx/_api.py"',
        'layer api = "httpx/_client.py"',
        'layer data = "d/**"',
        "allow api -> data",
        "deny api -> data",
        "deny api -> nowhere",
        "deny data -> data",
        "layr x",
      ].join("\n"),
    );
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(
      v.summaryText({ syntax: 1, semantic: 4 }),
    );
    // Exactly five rows, in line order.
    await expect(v.issues).toHaveText([
      "E004 policies/architecture.apl:2 duplicate layer 'api' (also declared in policies/architecture.apl:1)",
      "E002 policies/architecture.apl:5 conflicting rules — allow and deny both declared for api -> data (see line 4)",
      "E003 policies/architecture.apl:6 undeclared layer 'nowhere'",
      "E005 policies/architecture.apl:7 layer 'data' cannot deny itself: dependencies inside a layer are always allowed",
      "E001 policies/architecture.apl:8 expected 'layer', 'allow' or 'deny', found 'layr'",
    ]);
    // Lines 1, 3 and 4 are not flagged.
    await expect(v.lineNumbers).toHaveCount(8);
    await expect(v.flaggedLines).toHaveText(["2", "5", "6", "7", "8"]);
  });
});
