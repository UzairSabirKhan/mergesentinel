const { TopBar, SideMenu } = require("./components");

// Every signed-in screen shares the top bar, the menu and a level-1 heading.
class BasePage {
  /** @param {import('@playwright/test').Page} page */
  constructor(page) {
    this.page = page;
    this.topBar = new TopBar(page);
    this.menu = new SideMenu(page);
    this.heading = page.getByRole("heading", { level: 1 });
  }

  static titleOf(name) {
    return `${name} · MergeSentinel`;
  }
}

module.exports = { BasePage };
