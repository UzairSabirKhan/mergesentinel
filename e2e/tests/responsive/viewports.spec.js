// Responsive layout at the supported desktop widths (data-driven). UI-3 designs the dashboard for
// screens at least 1,280 px wide, so narrower widths are out of scope.
// A viewport is not a real device: it checks layout only, not touch, fonts or device browsers.
const { test, expect } = require("../../fixtures");
const viewports = require("../../test-data/viewports.json");

async function horizontalOverflow(page) {
  return page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
}

for (const vp of viewports) {
  test.describe(`${vp.name} ${vp.width}x${vp.height}`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height } });

    test(
      `TC62 pull request list fits ${vp.width}px`,
      { tag: ["@responsive", "@regression"] },
      async ({ httpxPulls: pulls }) => {
        await expect(pulls.menu.root).toBeVisible();
        await expect(pulls.topBar.searchBox).toBeVisible();
        await expect(pulls.applyButton).toBeInViewport();
        await expect(pulls.dataRows().first()).toBeVisible();
        expect(await horizontalOverflow(pulls.page)).toBeLessThanOrEqual(0);
      },
    );

    test(
      `TC63 report page fits ${vp.width}px`,
      { tag: ["@responsive", "@regression"] },
      async ({ reportPage, data }) => {
        await reportPage.open(data.pr1.id);
        await expect(reportPage.riskCard).toBeVisible();
        await expect(reportPage.changeImpactCard).toBeVisible();
        expect(await horizontalOverflow(reportPage.page)).toBeLessThanOrEqual(
          0,
        );
      },
    );
  });
}
