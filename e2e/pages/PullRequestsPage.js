const { BasePage } = require("./BasePage");

// M4 (FR4.1-FR4.6): list, summary, filters, sort, pages, open a report.
class PullRequestsPage extends BasePage {
  constructor(page) {
    super(page);
    this.textFilter = page.getByPlaceholder("Title or author");
    this.bandFilter = page.getByLabel("Risk band");
    this.statusFilter = page.getByLabel("Analysis status");
    this.qualityFilter = page.getByLabel("PR Quality Category");
    this.sort = page.getByLabel("Sort");
    this.applyButton = page.getByRole("button", { name: "Apply" });
    this.clearFilters = page.getByRole("link", { name: /^Clear filters/ });
    this.table = page.getByRole("table");
    this.noMatch = page.getByText("No pull requests match.");
    this.pager = page.getByRole("navigation", { name: "Pages" });
    this.nextPage = this.pager.getByRole("link", { name: "Next" });
    this.previousPage = this.pager.getByRole("link", { name: "Previous" });
  }

  async open(repositoryId, query = "") {
    await this.page.goto(
      `/pulls?repo=${repositoryId}${query ? `&${query}` : ""}`,
    );
  }

  /** filters: { text, band, status, quality, sort } using the visible option labels. */
  async applyFilters(filters) {
    if (filters.text !== undefined) await this.textFilter.fill(filters.text);
    if (filters.band)
      await this.bandFilter.selectOption({ label: filters.band });
    if (filters.status)
      await this.statusFilter.selectOption({ label: filters.status });
    if (filters.quality)
      await this.qualityFilter.selectOption({ label: filters.quality });
    if (filters.sort) await this.sort.selectOption({ label: filters.sort });
    await this.applyButton.click();
  }

  dataRows() {
    return this.table.locator("tbody tr").filter({ hasNot: this.noMatch });
  }

  row(number) {
    return this.dataRows().filter({
      has: this.page.getByText(`#${number}`, { exact: true }),
    });
  }

  summaryLine(total, page, pages) {
    return this.pager.getByText(
      `${total} pull requests · page ${page} of ${pages}`,
    );
  }

  async openPullRequest(number) {
    await this.row(number).getByRole("link").first().click();
  }
}

module.exports = { PullRequestsPage };
