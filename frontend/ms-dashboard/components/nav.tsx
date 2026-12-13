"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

const ENTRIES = [
  ["Repositories", "/repositories"],
  ["Pull Requests", "/pulls"],
  ["Health", "/health"],
  ["Architecture", "/architecture"],
  ["Team Quality", "/team-quality"],
  ["Model", "/model"],
  ["Policy Validator", "/policy-validator"],
  ["Configuration", "/configuration"],
] as const;

// FR2.1 / UI-2: every entry on every screen except sign-in; Members for admins only (UI-4).
export function Nav({ isAdmin }: { isAdmin: boolean }) {
  const path = usePathname();
  const repo = useSearchParams().get("repo");
  const entries = isAdmin ? [...ENTRIES, ["Members", "/members"] as const] : ENTRIES;
  return (
    <nav aria-label="Main" className="flex flex-col gap-0.5 p-3 text-sm">
      {entries.map(([name, href]) => {
        const active = path === href || path.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={repo ? `${href}?repo=${encodeURIComponent(repo)}` : href}
            aria-current={active ? "page" : undefined}
            className={`rounded px-3 py-1.5 ${active ? "bg-blue-50 font-medium text-blue-700" : "text-gray-700 hover:bg-gray-100"}`}
          >
            {name}
          </Link>
        );
      })}
    </nav>
  );
}
