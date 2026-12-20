const { BasePage } = require("./BasePage");

// M5 (demo subset of FR5.1-FR5.6): the governance report of one pull request.
class ReportPage extends BasePage {
  constructor(page) {
    super(page);
    this.backLink = page.getByRole("link", { name: "← Pull requests" });
    this.summary = page.locator("article header");
    this.riskCard = this.card("Risk");
    this.changeImpactCard = this.card("Change Impact Score");
    this.violationsCard = page.locator("section").filter({
      has: page.getByRole("heading", { name: /^New violations/ }),
    });
    this.failureAlert = page.getByRole("main").getByRole("alert");
    this.pendingNotice = page.getByText("Analysis is pending");
    this.notAdvisoryNote = page.getByText(
      "it does not block or approve merges",
    );
  }

  async open(pullRequestId) {
    await this.page.goto(`/pulls/${pullRequestId}`);
  }

  /** A card found by its own heading, so each check stays inside its card. */
  card(heading) {
    return this.page.locator("section").filter({
      has: this.page.getByRole("heading", { name: heading, exact: true }),
    });
  }

  violation(ruleId) {
    return this.violationsCard
      .getByRole("listitem")
      .filter({ hasText: ruleId });
  }
}

module.exports = { ReportPage };
