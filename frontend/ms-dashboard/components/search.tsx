"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useTransition } from "react";
import { searchAction } from "@/lib/actions";
import type { SearchResult } from "@/lib/types";

// UI-10 / FR2.3: finds pull requests by title and repositories by name; Ctrl+K or Cmd+K focuses it.
export function Search() {
  const input = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState("");
  const [result, setResult] = useState<SearchResult | null>(null);
  const [pending, start] = useTransition();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!q.trim()) return setResult(null);
    const timer = setTimeout(() => start(async () => setResult(await searchAction(q))), 200);
    return () => clearTimeout(timer);
  }, [q]);

  const empty = result && result.repositories.length === 0 && result.pull_requests.length === 0;
  return (
    <div className="relative w-80">
      <input
        ref={input}
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        onKeyDown={(e) => e.key === "Escape" && setQ("")}
        placeholder="Search…  (Ctrl+K)"
        aria-label="Search pull requests and repositories"
        className="w-full rounded border border-gray-300 bg-white px-3 py-1.5 text-sm focus:border-blue-600 focus:outline-none"
      />
      {result && (
        <div className="absolute z-10 mt-1 w-full rounded border border-gray-200 bg-white p-2 text-sm shadow-lg">
          {pending && <p className="text-gray-500">Searching…</p>}
          {empty && <p className="text-gray-500">No matches</p>}
          {result.repositories.map((r) => (
            <Link key={r.id} href={`/pulls?repo=${r.id}`} onClick={() => setQ("")} className="block rounded px-2 py-1 font-mono hover:bg-gray-100">
              {r.full_name}
            </Link>
          ))}
          {result.pull_requests.map((p) => (
            <Link key={p.id} href={`/pulls/${p.id}`} onClick={() => setQ("")} className="block rounded px-2 py-1 hover:bg-gray-100">
              <span className="font-mono text-gray-500">#{p.number}</span> {p.title}
              <span className="ml-1 font-mono text-xs text-gray-400">{p.repository}</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
