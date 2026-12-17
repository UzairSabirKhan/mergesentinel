// GitHub webhook receiver (FR12.1-FR12.5): signature check first, nothing stored when refused.
// None of these deliveries queues an analysis, so the seeded data stays unchanged.
const crypto = require("crypto");
const { test, expect, data } = require("../../fixtures");

const url = `/webhooks/github/${data.httpx.id}`;

function signed(payload, secret = data.seed.webhookSecret) {
  const body = JSON.stringify(payload);
  const signature =
    "sha256=" + crypto.createHmac("sha256", secret).update(body).digest("hex");
  return { body, signature };
}

function delivery(event, { body, signature }) {
  return {
    data: body,
    headers: {
      "Content-Type": "application/json",
      "X-GitHub-Event": event,
      "X-Hub-Signature-256": signature,
    },
  };
}

const pr = (base) => ({
  action: "opened",
  pull_request: {
    id: 9001,
    number: 900,
    head: { sha: "a".repeat(40), ref: "e2e/branch" },
    base: { ref: base },
  },
});

test(
  "TC03 a webhook with a wrong signature is rejected",
  { tag: ["@api", "@smoke", "@negative"] },
  async ({ anonymousApi }) => {
    const res = await anonymousApi.post(
      url,
      delivery("pull_request", {
        body: JSON.stringify(pr("master")),
        signature: "sha256=" + "0".repeat(64),
      }),
    );
    expect(res.status()).toBe(401);
    expect((await res.json()).detail).toBe("invalid signature");
  },
);

test(
  "TC51 a webhook signed with another secret is rejected",
  { tag: ["@api", "@negative"] },
  async ({ anonymousApi }) => {
    const res = await anonymousApi.post(
      url,
      delivery("pull_request", signed(pr("master"), "not-the-secret")),
    );
    expect(res.status()).toBe(401);
  },
);

test(
  "TC52 a correctly signed ping is answered with 200",
  { tag: ["@api", "@regression"] },
  async ({ anonymousApi }) => {
    const res = await anonymousApi.post(
      url,
      delivery("ping", signed({ zen: "Keep it logically awesome." })),
    );
    expect(res.status()).toBe(200);
    expect(await res.json()).toEqual({ status: "ok" });
  },
);

test(
  "TC53 a signed pull request into another branch is accepted and ignored",
  { tag: ["@api", "@regression"] },
  async ({ anonymousApi }) => {
    const res = await anonymousApi.post(
      url,
      delivery("pull_request", signed(pr("release/1.x"))),
    );
    expect(res.status()).toBe(202);
    expect((await res.json()).status).toBe("ignored");
  },
);

test(
  "TC54 a signed but malformed pull request payload is a 400",
  { tag: ["@api", "@negative"] },
  async ({ anonymousApi }) => {
    const res = await anonymousApi.post(
      url,
      delivery(
        "pull_request",
        signed({ action: "opened", pull_request: { number: 1 } }),
      ),
    );
    expect(res.status()).toBe(400);
  },
);

test(
  "TC55 a webhook for an unknown repository is a 404",
  { tag: ["@api", "@negative"] },
  async ({ anonymousApi }) => {
    const res = await anonymousApi.post(
      "/webhooks/github/no-such-repository",
      delivery("ping", signed({})),
    );
    expect(res.status()).toBe(404);
  },
);
