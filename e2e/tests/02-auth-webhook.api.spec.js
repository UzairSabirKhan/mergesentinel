const { test, expect } = require("@playwright/test");

const REPO_ID = process.env.MS_REPO_ID ?? "a524355f9d5f4fffbb574a536fbdf6c6";

test("TC02 dashboard API refuses a request without a session token @smoke", async ({
  request,
}) => {
  const res = await request.get("/api/repositories");
  expect(res.status()).toBe(401);
  expect(res.headers()["www-authenticate"]).toBe("Bearer");
});

test("TC03 webhook with a wrong signature is rejected @smoke", async ({
  request,
}) => {
  const res = await request.post(`/webhooks/github/${REPO_ID}`, {
    headers: {
      "X-GitHub-Event": "pull_request",
      "X-Hub-Signature-256": "sha256=" + "0".repeat(64),
    },
    data: { action: "opened" },
  });
  expect(res.status()).toBe(401);
  expect((await res.json()).detail).toBe("invalid signature");
});
