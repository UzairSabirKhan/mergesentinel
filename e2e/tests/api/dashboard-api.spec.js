// The dashboard API (FR2.3, FR4.1-FR4.6, FR5.1, FR8.2-FR8.6, FR15.9): GET and POST with a real
// Clerk session token, tenant scoping, and refusals.
const { test, expect, data } = require("../../fixtures");

const pulls = `/api/repositories/${data.httpx.id}/pulls`;
const validate = `/api/repositories/${data.httpx.id}/policy/validate`;

test.describe("Without a session", () => {
  test(
    "TC02 the API refuses a request without a session token",
    { tag: ["@api", "@smoke", "@negative"] },
    async ({ anonymousApi }) => {
      const res = await anonymousApi.get("/api/repositories");
      expect(res.status()).toBe(401);
      expect(res.headers()["www-authenticate"]).toBe("Bearer");
    },
  );

  test(
    "TC41 the API refuses a forged token",
    { tag: ["@api", "@negative"] },
    async ({ anonymousApi }) => {
      const res = await anonymousApi.get("/api/repositories", {
        headers: { Authorization: "Bearer not.a.jwt" },
      });
      expect(res.status()).toBe(401);
      expect((await res.json()).detail).toBe("invalid session");
    },
  );
});

test.describe("GET", () => {
  test(
    "TC42 GET /api/repositories lists only the organization's repositories",
    { tag: ["@api", "@smoke"] },
    async ({ api }) => {
      const res = await api.get("/api/repositories");
      expect(res.status()).toBe(200);
      expect(res.headers()["content-type"]).toContain("application/json");
      const body = await res.json();
      expect(body.map((r) => r.full_name)).toEqual([
        data.expressLite.fullName,
        data.httpx.fullName,
      ]);
      expect(body.find((r) => r.id === data.httpx.id)).toMatchObject({
        default_branch: "master",
        model_type: "baseline",
        analyzed_pull_requests: 25,
      });
    },
  );

  test(
    "TC43 GET pulls filters, sorts and pages",
    { tag: ["@api", "@regression"] },
    async ({ api }) => {
      const all = await (await api.get(pulls)).json();
      expect(all).toMatchObject({ total: 27, page: 1, page_size: 20 });
      expect(all.items).toHaveLength(20);

      const critical = await (
        await api.get(pulls, { params: { band: "critical" } })
      ).json();
      expect(critical.items.map((p) => p.number)).toEqual([4]);

      const byRisk = await (
        await api.get(pulls, { params: { sort: "risk" } })
      ).json();
      expect(byRisk.items.slice(0, 2).map((p) => p.number)).toEqual([4, 3]);

      const page2 = await (
        await api.get(pulls, { params: { page: 2 } })
      ).json();
      expect(page2.items.map((p) => p.number)).toEqual([7, 6, 5, 4, 3, 2, 1]);
    },
  );

  test(
    "TC44 GET pulls rejects an unknown filter value with 422",
    { tag: ["@api", "@negative"] },
    async ({ api }) => {
      expect(
        (await api.get(pulls, { params: { band: "extreme" } })).status(),
      ).toBe(422);
      expect((await api.get(pulls, { params: { page: 0 } })).status()).toBe(
        422,
      );
    },
  );

  test(
    "TC45 GET /api/pulls/{id} returns the full report of PR #1",
    { tag: ["@api", "@regression"] },
    async ({ api }) => {
      const res = await api.get(`/api/pulls/${data.pr1.id}`);
      expect(res.status()).toBe(200);
      const body = await res.json();
      expect(body.status).toBe("analyzed");
      expect(body.pull_request).toMatchObject({
        number: 1,
        risk_band: "low",
        violations: 3,
        quality_category: "low",
      });
      expect(body.report.violations.map((v) => v.rule_id)).toEqual(
        data.pr1.violations.map((v) => v.rule_id),
      );
    },
  );

  test(
    "TC46 GET /api/search finds by number and title within the organization only",
    { tag: ["@api", "@regression"] },
    async ({ api }) => {
      const byNumber = await (
        await api.get("/api/search", { params: { q: "#4" } })
      ).json();
      expect(byNumber.pull_requests.map((p) => p.title)).toEqual([
        "Rewrite the transport layer",
      ]);
      const otherTenant = await (
        await api.get("/api/search", { params: { q: "secret" } })
      ).json();
      expect(otherTenant).toEqual({ repositories: [], pull_requests: [] });
    },
  );

  test(
    "TC47 another organization's repository and pull request are 404, not 403",
    { tag: ["@api", "@negative"] },
    async ({ api }) => {
      expect(
        (
          await api.get(`/api/repositories/${data.otherTenant.id}/pulls`)
        ).status(),
      ).toBe(404);
      expect(
        (
          await api.get(`/api/pulls/${data.otherTenant.pullRequests[0].id}`)
        ).status(),
      ).toBe(404);
    },
  );
});

test.describe("POST", () => {
  test(
    "TC48 POST validate: a valid draft passes and nothing is saved",
    { tag: ["@api", "@regression"] },
    async ({ api }) => {
      const res = await api.post(validate, {
        data: {
          path: "policies/architecture.apl",
          text: 'layer api = "httpx/_api.py"\n',
        },
      });
      expect(res.status()).toBe(200);
      expect(await res.json()).toEqual({
        passed: true,
        issues: [],
        summary: { syntax: 0, semantic: 0, warning: 0, configuration: 0 },
      });
    },
  );

  test(
    "TC49 POST validate: errors are returned with code, kind and line",
    { tag: ["@api", "@regression"] },
    async ({ api }) => {
      const res = await api.post(validate, {
        data: {
          text: 'layer api = "httpx/_api.py"\ndeny api -> nowhere severity high\n',
        },
      });
      const body = await res.json();
      expect(body.passed).toBe(false);
      expect(body.issues).toEqual([
        expect.objectContaining({ code: "E003", kind: "semantic", line: 2 }),
      ]);
    },
  );

  test(
    "TC50 POST validate rejects a missing text (422) and a draft over 256 KiB (413)",
    { tag: ["@api", "@negative"] },
    async ({ api }) => {
      expect(
        (
          await api.post(validate, {
            data: { path: "policies/architecture.apl" },
          })
        ).status(),
      ).toBe(422);
      expect(
        (
          await api.post(validate, { data: { text: "#".repeat(300_000) } })
        ).status(),
      ).toBe(413);
    },
  );
});
