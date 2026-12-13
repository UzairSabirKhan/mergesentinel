import "server-only";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Calls ms-hosted with the Clerk session token as a Bearer header (D-217). Server side only. */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const base = process.env.MS_API_URL;
  if (!base) throw new ApiError(500, "MS_API_URL is not set");
  const token = await (await auth()).getToken();
  if (!token) redirect("/sign-in");
  const response = await fetch(`${base}${path}`, {
    ...init,
    cache: "no-store",
    headers: { ...init.headers, Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
  });
  if (response.status === 401) {
    // A signed-in user whose token the API refuses would loop through sign-in; show why instead
    // (usual causes: CLERK_JWT_KEY not set for the API, dashboard origin not in DASHBOARD_ORIGINS).
    const detail = await response.json().catch(() => ({}));
    throw new ApiError(401, `The API refused this session (${detail.detail ?? "unauthorized"}). Check CLERK_JWT_KEY and DASHBOARD_ORIGINS on the API.`);
  }
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof detail.detail === "string" ? detail.detail : response.statusText);
  }
  return response.json() as Promise<T>;
}
