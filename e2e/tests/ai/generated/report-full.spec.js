// spec: specs/mergesentinel-plan.md (scenario 3.2)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Pull request report", () => {
  test("Full report of pull request 1", async ({ reportPage, data }) => {
    const { summary, riskCard, changeImpactCard, violationsCard } = reportPage;

    // 1. Open REPORT(e2e000000000000000000000000p0001).
    await reportPage.open(data.pr1.id);
    await expect(reportPage.page).toHaveURL(
      /\/pulls\/e2e000000000000000000000000p0001$/,
    );

    await expect(reportPage.heading).toHaveText(
      "#1 Reuse the client's default sentinel in the transport",
    );
    await expect(summary).toContainText("UzairSabirKhan ·");
    await expect(summary).toContainText("demo/transport-shortcut → master");
    await expect(summary).toContainText("head 0000000");
    await expect(summary.getByText("Analyzed", { exact: true })).toBeVisible();
    await expect(
      summary.getByText("Low quality", { exact: true }),
    ).toBeVisible();

    await expect(riskCard.getByText("0.01", { exact: true })).toBeVisible();
    await expect(riskCard.getByText("Low", { exact: true })).toBeVisible();
    await expect(riskCard.getByText("baseline model")).toBeVisible();

    const contributions = riskCard.getByRole("row");
    await expect(contributions).toHaveCount(3);
    await expect(contributions.nth(0).getByRole("cell")).toHaveText([
      "lines_added",
      "1",
      "-2.80",
    ]);
    await expect(contributions.nth(1).getByRole("cell")).toHaveText([
      "delta_complexity",
      "0",
      "-0.48",
    ]);
    await expect(contributions.nth(2).getByRole("cell")).toHaveText([
      "change_impact",
      "0.600",
      "-0.47",
    ]);
    await expect(
      riskCard.getByText("Contributions are on the log-odds scale."),
    ).toBeVisible();

    await expect(
      changeImpactCard.getByText("0.60", { exact: true }),
    ).toBeVisible();
    await expect(
      changeImpactCard.getByText(
        "2 direct dependents, 34 indirect, 5 modules affected",
      ),
    ).toBeVisible();
    await expect(
      changeImpactCard.getByRole("heading", { name: "CDI delta" }),
    ).toBeVisible();
    await expect(
      changeImpactCard.getByText(/^\+0\.21\s*Limited Debt Mode, provisional$/),
    ).toBeVisible();
    // The duplication value is not asserted: it is unrounded (scenario 5.4).
    await expect(
      changeImpactCard.getByText(
        /^complexity \+0 · coupling \+1 · duplication [^·]+ · violations \+1$/,
      ),
    ).toBeVisible();

    await expect(
      violationsCard.getByRole("heading", { name: "New violations (3)" }),
    ).toBeVisible();
    await expect(reportPage.notAdvisoryNote).toHaveText(
      "AI summary: not part of this release. MergeSentinel reports findings only; it does not block or approve merges.",
    );

    // 2. Read the three violations in order.
    const violations = violationsCard.getByRole("listitem");
    await expect(violations).toHaveCount(3);

    const first = violations.nth(0).getByRole("paragraph");
    await expect(first.nth(0).locator("span")).toHaveText([
      "High",
      "httpx/_transports/default.py:38",
      "deny:transports->client",
    ]);
    await expect(first.nth(1)).toHaveText(
      "'httpx/_transports/default.py' (transports) imports 'httpx/_client.py' (client); denied by 'deny transports -> client'",
    );
    await expect(first.nth(2)).toHaveText(
      "Fix: remove the import or move the code out of layer client",
    );

    const second = violations.nth(1).getByRole("paragraph");
    await expect(second.nth(0).locator("span")).toHaveText([
      "Medium",
      "httpx/_transports/default.py",
      "builtin:coupling",
    ]);
    await expect(second.nth(1)).toHaveText(
      "'httpx/_transports/default.py' has fan-out 8, above the limit of 7",
    );
    await expect(second.nth(2)).toHaveText(
      "Fix: split the file or reduce its dependencies",
    );

    const third = violations.nth(2).getByRole("paragraph");
    await expect(third.nth(0).locator("span")).toHaveText([
      "Medium",
      "httpx/_transports/default.py",
      "custom:TRANSPORT_IMPORT_ALLOWLIST",
    ]);
    await expect(third.nth(1)).toHaveText(
      "transport imports httpx/_client.py, which is outside its allow list",
    );
    await expect(third).toHaveCount(2);
    await expect(violations.nth(2).getByText(/^Fix:/)).toHaveCount(0);
  });
});
