const { BasePage } = require("./BasePage");

// M2 (demo subset): the organization's onboarded repositories.
class RepositoriesPage extends BasePage {
  static PATH = "/repositories";

  constructor(page) {
    super(page);
    this.table = page.getByRole("table");
    this.emptyState = page.getByText("No repositories yet.");
  }

  async open() {
    await this.page.goto(RepositoriesPage.PATH);
  }

  row(fullName) {
    return this.table.getByRole("row").filter({ hasText: fullName });
  }

  dataRows() {
    return this.table.locator("tbody tr");
  }

  async openRepository(fullName) {
    await this.row(fullName).getByRole("link", { name: fullName }).click();
  }
}

module.exports = { RepositoriesPage };
