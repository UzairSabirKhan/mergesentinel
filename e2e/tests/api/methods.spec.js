// PUT, PATCH and DELETE. MergeSentinel's API has no update or delete endpoints by design: the
// dashboard only reads, and policies change only through commits. These tests verify the API
// refuses those methods (405 with an Allow header) before any authentication or data access.
const { test, expect, data } = require("../../fixtures");

const endpoints = [
  { name: "/api/repositories", path: "/api/repositories", allow: "GET" },
  {
    name: "/api/repositories/{id}/pulls",
    path: `/api/repositories/${data.httpx.id}/pulls`,
    allow: "GET",
  },
  { name: "/api/pulls/{id}", path: `/api/pulls/${data.pr1.id}`, allow: "GET" },
  {
    name: "/api/repositories/{id}/policy/validate",
    path: `/api/repositories/${data.httpx.id}/policy/validate`,
    allow: "POST",
  },
  {
    name: "/webhooks/github/{id}",
    path: `/webhooks/github/${data.httpx.id}`,
    allow: "POST",
  },
];

for (const method of ["PUT", "PATCH", "DELETE"]) {
  for (const e of endpoints) {
    test(
      `TC56 ${method} ${e.name} is refused with 405`,
      { tag: ["@api", "@negative"] },
      async ({ anonymousApi }) => {
        const res = await anonymousApi.fetch(e.path, {
          method,
          data: { name: "changed" },
        });
        expect(res.status()).toBe(405);
        expect(res.headers()["allow"]).toBe(e.allow);
      },
    );
  }
}

test(
  "TC57 the refused methods changed nothing",
  { tag: ["@api", "@regression"] },
  async ({ api }) => {
    const res = await api.get(`/api/pulls/${data.pr1.id}`);
    expect((await res.json()).pull_request.title).toBe(data.pr1.title);
  },
);
