// spec: specs/mergesentinel-plan.md (scenario 3.3)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request report", () => {
  test("Critical report with two violations", async ({ reportPage, data }) => {
    const { summary, riskCard, changeImpactCard, violationsCard } = reportPage;

    // 1. Open REPORT(e2e000000000000000000000000p0004).
    await reportPage.open(data.pullRequest(data.httpx, 4).id);
    await expect(reportPage.page).toHaveURL(
      /\/pulls\/e2e000000000000000000000000p0004$/,
    );
    await expect(reportPage.heading).toHaveText(
      "#4 Rewrite the transport layer",
    );

    await expect(riskCard.getByText("0.91", { exact: true })).toBeVisible();
    await expect(riskCard.getByText("Critical", { exact: true })).toBeVisible();
    await expect(
      summary.getByText("Low quality", { exact: true }),
    ).toBeVisible();
    await expect(
      riskCard.getByRole("row").filter({ hasText: "lines_added" }).getByRole(
        "cell",
      ),
    ).toHaveText(["lines_added", "1200", "-1.20"]);

    await expect(
      violationsCard.getByRole("heading", { name: "New violations (3)" }),
    ).toBeVisible();
    const violations = violationsCard.getByRole("listitem");
    await expect(violations).toHaveCount(2);

    const first = violations.nth(0).getByRole("paragraph");
    await expect(first.nth(0).locator("span")).toHaveText([
      "High",
      "httpx/_transports/http2.py:12",
      "deny:transports->client",
    ]);
    await expect(first.nth(1)).toHaveText(
      "'httpx/_transports/http2.py' (transports) imports 'httpx/_client.py' (client); denied by 'deny transports -> client'",
    );
    await expect(first.nth(2)).toHaveText(
      "Fix: remove the import or move the code out of layer client",
    );

    const second = violations.nth(1).getByRole("paragraph");
    await expect(second.nth(0).locator("span")).toHaveText([
      "Critical",
      "httpx/_transports/http2.py:14",
      "deny:transports->api",
    ]);
    await expect(second.nth(1)).toHaveText(
      "'httpx/_transports/http2.py' (transports) imports 'httpx/_api.py' (api); denied by 'deny transports -> api'",
    );
    await expect(second.nth(2)).toHaveText(
      "Fix: remove the import or move the code out of layer api",
    );

    await expect(
      changeImpactCard.getByText(
        "Fewer than 30 recorded merges, so no CDI yet.",
      ),
    ).toBeVisible();
  });
});
