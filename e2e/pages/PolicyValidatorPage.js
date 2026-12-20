const { BasePage } = require("./BasePage");

// M8 (FR8.1-FR8.6): editor with line numbers, errors by line, summary by type, Clear.
class PolicyValidatorPage extends BasePage {
  constructor(page) {
    super(page);
    this.filePath = page.getByLabel("File path");
    this.editor = page.getByLabel("Policy text");
    // The gutter is aria-hidden on purpose, so only CSS can reach it.
    this.lineNumbers = page.locator("ol[aria-hidden] li");
    this.flaggedLines = page.locator("ol[aria-hidden] li.bg-red-100");
    this.validateButton = page.getByRole("button", { name: /^Validat/ }); // "Validate" / "Validating…"
    this.clearButton = page.getByRole("button", { name: "Clear" });
    this.passed = page.getByText("Validation passed");
    this.failed = page.getByText("Validation failed");
    this.summary = page.getByText(/^Syntax errors: \d+/);
    this.error = page.getByRole("main").getByRole("alert"); // Next.js adds its own empty alert outside main
    this.issues = page.locator("ul li.font-mono");
  }

  async open(repositoryId) {
    await this.page.goto(`/policy-validator?repo=${repositoryId}`);
  }

  async validate(text, path) {
    if (path) await this.filePath.fill(path);
    await this.editor.fill(text);
    await this.validateButton.click();
  }

  issue(code, path, line) {
    return this.issues.filter({ hasText: `${code} ${path}:${line}` });
  }

  lineNumber(n) {
    return this.lineNumbers.nth(n - 1);
  }

  summaryText({
    syntax = 0,
    semantic = 0,
    configuration = 0,
    warning = 0,
  } = {}) {
    return `Syntax errors: ${syntax} · Semantic errors: ${semantic} · Configuration errors: ${configuration} · Warnings: ${warning}`;
  }
}

module.exports = { PolicyValidatorPage };
