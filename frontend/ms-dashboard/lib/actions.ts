"use server";

import { api } from "./api";
import type { SearchResult, ValidationResult } from "./types";

export async function searchAction(q: string): Promise<SearchResult> {
  const query = q.trim().slice(0, 200);
  if (!query) return { repositories: [], pull_requests: [] };
  return api<SearchResult>(`/api/search?q=${encodeURIComponent(query)}`);
}

/** M8: checks the draft against the repository's policy set; nothing is written (FR8.6). */
export async function validateAction(repositoryId: string, path: string, text: string): Promise<ValidationResult> {
  return api<ValidationResult>(`/api/repositories/${encodeURIComponent(repositoryId)}/policy/validate`, {
    method: "POST",
    body: JSON.stringify({ path, text }),
  });
}
