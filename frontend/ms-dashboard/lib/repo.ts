import "server-only";
import { cookies } from "next/headers";
import { api } from "./api";
import type { Repository } from "./types";

export const REPO_COOKIE = "ms_repo";

/** The tenant's repositories and the selected one (FR2.2): ?repo=, else the cookie, else the first. */
export async function selectedRepository(fromQuery?: string): Promise<{ repos: Repository[]; repo: Repository | null }> {
  const repos = await api<Repository[]>("/api/repositories");
  const remembered = (await cookies()).get(REPO_COOKIE)?.value;
  const repo = repos.find((r) => r.id === fromQuery) ?? repos.find((r) => r.id === remembered) ?? repos[0] ?? null;
  return { repos, repo };
}
