// M1: the only page reachable without a session.
class SignInPage {
  static PATH = "/sign-in";
  static TITLE = "Sign in · MergeSentinel";

  /** @param {import('@playwright/test').Page} page */
  constructor(page) {
    this.page = page;
    this.heading = page.getByRole("heading", {
      name: "MergeSentinel",
      exact: true,
    });
    this.intro = page.getByText("Sign in with GitHub to see your organization");
    this.githubButton = page.getByRole("button", { name: /GitHub/ });
  }

  async open() {
    await this.page.goto(SignInPage.PATH);
  }
}

module.exports = { SignInPage };
