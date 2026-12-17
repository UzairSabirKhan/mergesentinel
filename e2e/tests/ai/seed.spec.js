// Seed test for the Playwright Test Agents (planner, generator, healer). The agents run this
// first to get a signed-in page on the seeded data, then explore from there.
// Generated tests go in tests/ai/generated/; they are kept apart from the hand-written suite so
// the two can be compared.
const { test, expect } = require("../../fixtures");

test("seed for agent exploration", async ({ httpxPulls: pulls }) => {
  await expect(pulls.heading).toContainText("UzairSabirKhan/httpx");
  await expect(pulls.dataRows()).toHaveCount(20);
});
