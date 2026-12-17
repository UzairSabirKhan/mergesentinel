// M8 (FR8.1-FR8.6): the Policy Validator, positive, negative and data-driven.
const { test, expect } = require("../../fixtures");
const drafts = require("../../test-data/validator-drafts.json");

// The policy committed in the seeded repository, so validating it unchanged must pass.
const COMMITTED = [
  "# httpx layering, from its package structure: the client sits on top of the transports.",
  'layer api        = "httpx/_api.py"',
  'layer client     = "httpx/_client.py"',
  'layer transports = "httpx/_transports/**"',
  "deny transports -> client severity high",
  "deny transports -> api severity critical",
].join("\n");

test.beforeEach(async ({ validatorPage, data }) => {
  await validatorPage.open(data.httpx.id);
  await expect(validatorPage.filePath).toHaveValue("policies/architecture.apl");
});

test(
  "TC09 the committed policy passes with zero issues of every type",
  { tag: "@smoke" },
  async ({ validatorPage: v }) => {
    await v.validate(COMMITTED);
    await expect(v.passed).toBeVisible();
    await expect(v.summary).toHaveText(v.summaryText());
    await expect(v.flaggedLines).toHaveCount(0);
    await expect(v.lineNumbers).toHaveCount(6);
  },
);

test(
  "TC10 an invalid draft fails, flags its lines, and Clear resets everything",
  { tag: ["@regression", "@negative"] },
  async ({ validatorPage: v }) => {
    await v.validate(
      [
        'layer api = "httpx/_api.py"',
        "deny api -> api severity high",
        "layr x",
      ].join("\n"),
    );
    await expect(v.failed).toBeVisible();
    await expect(v.summary).toHaveText(
      v.summaryText({ syntax: 1, semantic: 1 }),
    );
    await expect(v.issue("E005", "policies/architecture.apl", 2)).toBeVisible();
    await expect(v.issue("E001", "policies/architecture.apl", 3)).toBeVisible();
    await expect(v.lineNumber(2)).toHaveClass(/bg-red-100/);
    await expect(v.lineNumber(3)).toHaveClass(/bg-red-100/);
    await expect(v.lineNumber(1)).not.toHaveClass(/bg-red-100/);

    await v.clearButton.click();
    await expect(v.editor).toHaveValue("");
    await expect(v.failed).toBeHidden();
    await expect(v.lineNumbers).toHaveCount(1);
  },
);

test.describe("Data-driven drafts", () => {
  for (const d of drafts) {
    test(
      `TC30 draft: ${d.case}`,
      { tag: "@regression" },
      async ({ validatorPage: v }) => {
        await v.validate(d.lines.join("\n"), d.path);
        await expect(d.passed ? v.passed : v.failed).toBeVisible();
        const counts = { syntax: 0, semantic: 0, configuration: 0, warning: 0 };
        for (const i of d.issues) counts[i.kind] += 1;
        await expect(v.summary).toHaveText(v.summaryText(counts));
        await expect(v.issues).toHaveCount(d.issues.length);
        for (const i of d.issues) {
          await expect(v.issue(i.code, d.path, i.line)).toBeVisible();
        }
      },
    );
  }
});
