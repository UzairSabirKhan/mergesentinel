// spec: specs/mergesentinel-plan.md (scenario 4.4)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Policy Validator", () => {
  test("E001 syntax errors", async ({ validatorPage: v, data }) => {
    await v.open(data.httpx.id);
    await expect(v.filePath).toHaveValue("policies/architecture.apl");

    const drafts = [
      // 1. Validate a draft with the unknown keyword 'layr' on line 2.
      {
        lines: ['layer api = "httpx/_api.py"', "layr client"],
        errorLine: 2,
        message: "expected 'layer', 'allow' or 'deny', found 'layr'",
      },
      // 2. Validate a draft with the severity 'urgent' on line 3.
      {
        lines: [
          'layer api = "httpx/_api.py"',
          'layer client = "httpx/_client.py"',
          "deny client -> api severity urgent",
        ],
        errorLine: 3,
        message:
          "invalid severity 'urgent' — expected low, medium, high or critical",
      },
      // 3. Validate a draft with the closing quote missing.
      {
        lines: ['layer api = "httpx/_api.py'],
        errorLine: 1,
        message: "unterminated string",
      },
      // 4. Validate a draft that uses '->>' in an allow rule.
      {
        lines: [
          'layer api = "httpx/_api.py"',
          'layer client = "httpx/_client.py"',
          "allow client ->> api",
        ],
        errorLine: 3,
        message: "'->>' is only valid in deny rules",
      },
      // 5. Validate a draft with the unexpected character '@'.
      {
        lines: ["layer api = @"],
        errorLine: 1,
        message: "unexpected character '@'",
      },
      // 6. Validate a draft that uses '->>' against a package.
      {
        lines: ['layer api = "httpx/_api.py"', 'deny api ->> package "requests"'],
        errorLine: 2,
        message: "'->>' cannot target a package",
      },
      // 7. Validate a draft that names a layer 'package'.
      {
        lines: ['layer package = "x/**"'],
        errorLine: 1,
        message: "'package' is a reserved word and cannot be a layer name",
      },
      // 8. Validate a draft with an empty pattern.
      {
        lines: ['layer api = ""'],
        errorLine: 1,
        message: "empty pattern",
      },
    ];

    for (const { lines, errorLine, message } of drafts) {
      await v.validate(lines.join("\n"));
      await expect(v.failed).toBeVisible();
      await expect(v.passed).toBeHidden();
      await expect(v.summary).toHaveText(v.summaryText({ syntax: 1 }));
      // Exactly one issue, with its complete text.
      await expect(v.issues).toHaveText([
        `E001 policies/architecture.apl:${errorLine} ${message}`,
      ]);
      await expect(v.lineNumbers).toHaveCount(lines.length);
      await expect(v.flaggedLines).toHaveText([String(errorLine)]);

      // Clear so the next draft cannot pass on this draft's panel.
      await v.clearButton.click();
      await expect(v.failed).toBeHidden();
      await expect(v.issues).toHaveCount(0);
    }
  });
});
