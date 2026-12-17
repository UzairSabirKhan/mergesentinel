// Test evidence on purpose (screenshots attached to the HTML report). Failure evidence (screenshot,
// video, trace) is configured for every test in playwright.config.js.
const { test, expect } = require("../../fixtures");

test(
  "TC64 capture report evidence for PR #1",
  { tag: "@evidence" },
  async ({ reportPage, data }, testInfo) => {
    await reportPage.open(data.pr1.id);
    await expect(reportPage.heading).toContainText("#1");

    const full = testInfo.outputPath("report-full.png");
    await reportPage.page.screenshot({ path: full, fullPage: true });
    await testInfo.attach("report (full page)", {
      path: full,
      contentType: "image/png",
    });

    const violations = testInfo.outputPath("violations.png");
    await reportPage.violationsCard.screenshot({ path: violations });
    await testInfo.attach("violations card", {
      path: violations,
      contentType: "image/png",
    });
  },
);
