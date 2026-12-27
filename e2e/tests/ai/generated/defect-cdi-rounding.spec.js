// spec: specs/mergesentinel-plan.md (scenario 5.4)
// seed: tests/ai/seed.spec.js
const { test, expect } = require("../../../fixtures");

test.describe("Known defects", () => {
  test(
    "CDI component values should be rounded",
    { tag: "@defect" },
    async ({ reportPage, data }) => {
      const components =
        reportPage.changeImpactCard.getByText(/duplication \S+/);

      // 1. Open REPORT(e2e000000000000000000000000p0001) and read the CDI components line.
      await reportPage.open(data.pr1.id);
      await expect(components).toHaveText(/duplication [+\-−]?\d/);
      const line = await components.innerText();
      const duplication = line.match(/duplication (\S+)/)[1];

      test.fail(true, "The duplication value is shown unrounded");
      expect(duplication).toMatch(/^[+\-−]?\d+(\.\d{1,3})?$/);
    },
  );
});
