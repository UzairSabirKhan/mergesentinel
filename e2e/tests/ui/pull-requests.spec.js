// M4 (FR4.1-FR4.6): locators, actions, data-driven filters, sort and pages.
const { test, expect } = require("../../fixtures");
const filterCases = require("../../test-data/pull-filters.json");

test(
  "TC05 pull request list controls are found by several locator strategies",
  { tag: "@regression" },
  async ({ httpxPulls: pulls }) => {
    await expect(pulls.heading).toContainText("Pull Requests"); // role
    await expect(pulls.menu.link("Pull Requests")).toHaveAttribute(
      "aria-current",
      "page",
    ); // role + name
    await expect(pulls.textFilter).toBeVisible(); // placeholder
    await expect(pulls.bandFilter).toBeVisible(); // label
    await expect(pulls.applyButton).toBeEnabled(); // role + name
    await expect(pulls.page.locator('select[name="sort"]')).toHaveValue(
      "newest",
    ); // CSS
    await expect(pulls.page.locator('//th[text()="Risk"]')).toBeVisible(); // XPath
    // Page 1 holds #27 to #8 (newest first), so PR #1 is not on it.
    await expect(pulls.row(27)).toContainText("0.45"); // filter()
    await expect(pulls.row(27)).toContainText("Medium");
    await expect(pulls.dataRows().first()).toContainText("#27"); // first()
    await expect(pulls.dataRows().last()).toContainText("#8"); // last()
  },
);

test(
  "TC06 an unknown text filter shows the empty state (fill + Enter)",
  { tag: "@negative" },
  async ({ httpxPulls: pulls }) => {
    await pulls.textFilter.fill("zzz-no-such-pr");
    await pulls.textFilter.press("Enter");
    await expect(pulls.page).toHaveURL(/q=zzz-no-such-pr/);
    await expect(pulls.noMatch).toBeVisible();
    await expect(pulls.clearFilters).toContainText("q: zzz-no-such-pr");
  },
);

test(
  "TC07 risk band filter keeps PR #1 for Low and drops it for Critical, Clear restores it",
  { tag: "@regression" },
  async ({ httpxPulls: pulls }) => {
    await pulls.bandFilter.selectOption("low"); // by value
    await pulls.applyButton.click();
    await expect(pulls.page).toHaveURL(/band=low/);
    await expect(pulls.row(1)).toBeVisible();

    await pulls.applyFilters({ band: "Critical" }); // by visible label
    await expect(pulls.row(1)).toHaveCount(0);
    await expect(pulls.row(4)).toBeVisible();

    await pulls.clearFilters.click();
    await expect(pulls.page).not.toHaveURL(/band=/);
    await expect(pulls.dataRows()).toHaveCount(20);
  },
);

test.describe("Data-driven filters", () => {
  for (const c of filterCases) {
    test(
      `TC21 filter: ${c.case}`,
      { tag: "@regression" },
      async ({ httpxPulls: pulls }) => {
        await pulls.applyFilters(c.filters);
        if (c.total === 0) {
          await expect(pulls.noMatch).toBeVisible();
          await expect(pulls.dataRows()).toHaveCount(0);
          return;
        }
        const pages = Math.ceil(c.total / 20);
        await expect(pulls.summaryLine(c.total, 1, pages)).toBeVisible();
        await expect(pulls.dataRows()).toHaveCount(Math.min(c.total, 20));
        await expect(pulls.dataRows().first()).toContainText(`#${c.first}`);
      },
    );
  }
});

test(
  "TC22 Next and Previous move between pages of 20",
  { tag: "@regression" },
  async ({ httpxPulls: pulls }) => {
    await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
    await expect(pulls.previousPage).toHaveCount(0);
    await pulls.nextPage.click();
    await expect(pulls.page).toHaveURL(/page=2/);
    await expect(pulls.summaryLine(27, 2, 2)).toBeVisible();
    await expect(pulls.dataRows()).toHaveCount(7);
    await expect(pulls.row(1)).toBeVisible();
    await expect(pulls.nextPage).toHaveCount(0);
    await pulls.previousPage.click();
    await expect(pulls.summaryLine(27, 1, 2)).toBeVisible();
  },
);

test(
  "TC23 a row link opens that pull request's report",
  { tag: "@regression" },
  async ({ httpxPulls: pulls, reportPage, data }) => {
    await pulls.applyFilters({ band: "Critical" });
    await pulls.openPullRequest(4);
    await expect(reportPage.page).toHaveURL(
      new RegExp(`/pulls/${data.pullRequest(data.httpx, 4).id}$`),
    );
    await expect(reportPage.heading).toContainText(
      "Rewrite the transport layer",
    );
  },
);
