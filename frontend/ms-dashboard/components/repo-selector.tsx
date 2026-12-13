"use client";

import { usePathname, useRouter } from "next/navigation";
import type { Repository } from "@/lib/types";

// FR2.2: the repository the repository-scoped screens show; remembered in a cookie.
export function RepoSelector({ repos, selected }: { repos: Repository[]; selected: string | null }) {
  const router = useRouter();
  const path = usePathname();
  if (repos.length === 0) return <span className="text-sm text-gray-500">No repositories onboarded</span>;
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="sr-only">Repository</span>
      <select
        className="rounded border border-gray-300 bg-white px-2 py-1 font-mono text-sm"
        value={selected ?? ""}
        onChange={(e) => {
          document.cookie = `ms_repo=${encodeURIComponent(e.target.value)}; path=/; samesite=lax`;
          const target = path.startsWith("/pulls/") ? "/pulls" : path;
          router.push(`${target}?repo=${encodeURIComponent(e.target.value)}`);
        }}
      >
        {repos.map((r) => (
          <option key={r.id} value={r.id}>
            {r.full_name}
          </option>
        ))}
      </select>
    </label>
  );
}
