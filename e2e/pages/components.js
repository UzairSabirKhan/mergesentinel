// Components shown on every signed-in screen (UI-2): the top bar and the main menu.

class TopBar {
  /** @param {import('@playwright/test').Page} page */
  constructor(page) {
    this.page = page;
    this.root = page.locator("header");
    this.logo = this.root.getByRole("link", { name: "MergeSentinel" });
    this.repositorySelector = this.root.getByRole("combobox", {
      name: "Repository",
    });
    this.searchBox = page.getByLabel("Search pull requests and repositories");
    // The results panel is the element right after the search box (no role of its own).
    this.searchResults = this.searchBox.locator(
      "xpath=following-sibling::div[1]",
    );
    this.noMatches = this.searchResults.getByText("No matches");
  }

  async focusSearchWithShortcut() {
    await this.page.keyboard.press("Control+k");
  }

  async search(term) {
    await this.searchBox.fill(term);
  }

  resultLinks() {
    return this.searchResults.getByRole("link");
  }

  // exact: a pull request link also contains its repository's name (ignored for a RegExp name).
  async openResult(name) {
    await this.searchResults.getByRole("link", { name, exact: true }).click();
  }

  async clearSearchWithEscape() {
    await this.searchBox.press("Escape");
  }

  async selectRepository(fullName) {
    await this.repositorySelector.selectOption({ label: fullName });
  }
}

class SideMenu {
  static ENTRIES = [
    "Repositories",
    "Pull Requests",
    "Health",
    "Architecture",
    "Team Quality",
    "Model",
    "Policy Validator",
    "Configuration",
  ];

  /** @param {import('@playwright/test').Page} page */
  constructor(page) {
    this.page = page;
    this.root = page.getByRole("navigation", { name: "Main" });
  }

  link(name) {
    return this.root.getByRole("link", { name, exact: true });
  }

  activeLink() {
    return this.root.locator('[aria-current="page"]');
  }

  async open(name) {
    await this.link(name).click();
  }
}

module.exports = { TopBar, SideMenu };
