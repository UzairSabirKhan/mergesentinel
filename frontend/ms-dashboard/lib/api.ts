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
  if (response.status === 401) redirect("/sign-in");
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof detail.detail === "string" ? detail.detail : response.statusText);
  }
  return response.json() as Promise<T>;
}
