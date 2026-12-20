// Visual regression: compare parts of the UI with approved baseline images.
// Baselines depend on the operating system, browser and fonts, so they are kept for Chromium on
// Linux only, and CI skips @visual until baselines made in CI are approved.
// First run, or after an approved change:  npx playwright test tests/visual --project=chromium --update-snapshots
const { test, expect } = require("../../fixtures");

// By project, not browserName: Edge is also "chromium" but renders differently.
test.beforeEach(async () => {
  test.skip(
    test.info().project.name !== "chromium",
    "baselines are kept for the chromium project only",
  );
});

test.describe("Visual baselines", { tag: "@visual" }, () => {
  test("TC58 repositories table", async ({ repositoriesPage }) => {
    await repositoriesPage.open();
    await expect(repositoriesPage.table).toHaveScreenshot(
      "repositories-table.png",
    );
  });

  test("TC59 report of PR #1: risk, impact and violations", async ({
    reportPage,
    data,
  }) => {
    await reportPage.open(data.pr1.id);
    await expect(reportPage.riskCard).toHaveScreenshot("report-risk-card.png");
    await expect(reportPage.violationsCard).toHaveScreenshot(
      "report-violations.png",
    );
  });

  test("TC60 report header, with the analysis time masked", async ({
    reportPage,
    data,
  }) => {
    await reportPage.open(data.pr1.id);
    await expect(reportPage.summary).toHaveScreenshot("report-header.png", {
      mask: [reportPage.summary.getByText(/analyzed /)],
    });
  });

  test("TC61 Policy Validator with a failed draft", async ({
    validatorPage,
    data,
  }) => {
    await validatorPage.open(data.httpx.id);
    await validatorPage.validate(
      [
        'layer api = "httpx/_api.py"',
        "deny api -> api severity high",
        "layr x",
      ].join("\n"),
    );
    await expect(validatorPage.failed).toBeVisible();
    await expect(validatorPage.page.locator("main")).toHaveScreenshot(
      "validator-failed.png",
    );
  });
});
