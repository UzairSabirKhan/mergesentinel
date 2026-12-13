import type { Metadata } from "next";
import Link from "next/link";
import { QualityPill, Risk, StatusPill } from "@/components/badges";
import { api } from "@/lib/api";
import { selectedRepository } from "@/lib/repo";
import type { PullPage } from "@/lib/types";

export const metadata: Metadata = { title: "Pull Requests" };

type Search = Promise<Record<string, string | string[] | undefined>>;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
const FILTERS = ["q", "band", "status", "quality", "sort"] as const;

// M4 (FR4.1-FR4.6): list, summary, filters, sort, pages, open report.
export default async function PullsPage({ searchParams }: { searchParams: Search }) {
  const params = await searchParams;
  const { repo } = await selectedRepository(one(params.repo));
  if (!repo) return <p className="text-sm text-gray-600">No repository selected.</p>;
  const query = new URLSearchParams();
  for (const key of FILTERS) if (one(params[key])) query.set(key, one(params[key]));
  query.set("page", one(params.page) || "1");
  const data = await api<PullPage>(`/api/repositories/${repo.id}/pulls?${query}`);
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  const link = (page: number) => {
    const next = new URLSearchParams(query);
    next.set("page", String(page));
    next.set("repo", repo.id);
    return `/pulls?${next}`;
  };
  const active = FILTERS.filter((k) => k !== "sort" && one(params[k]));
  const select = "rounded border border-gray-300 bg-white px-2 py-1.5 text-sm";
  return (
    <section>
      <h1 className="text-xl font-semibold">Pull Requests <span className="font-mono text-base text-gray-500">{repo.full_name}</span></h1>
      <dl className="mt-3 flex gap-6 text-sm">
        <div><dt className="text-gray-500">Model</dt><dd>{repo.model_type === "baseline" ? "Baseline" : "Repository-specific"}</dd></div>
        <div><dt className="text-gray-500">Analyzed pull requests</dt><dd>{repo.analyzed_pull_requests}</dd></div>
        <div><dt className="text-gray-500">Average risk</dt><dd className="font-mono">{repo.average_risk === null ? "—" : repo.average_risk.toFixed(2)}</dd></div>
      </dl>
      <form className="mt-4 flex flex-wrap items-center gap-2" action="/pulls">
        <input type="hidden" name="repo" value={repo.id} />
        <input name="q" defaultValue={one(params.q)} placeholder="Title or author" aria-label="Filter by title or author" className={`${select} w-56`} />
        <select name="band" defaultValue={one(params.band)} aria-label="Risk band" className={select}>
          <option value="">Any risk band</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="critical">Critical</option>
        </select>
        <select name="status" defaultValue={one(params.status)} aria-label="Analysis status" className={select}>
          <option value="">Any status</option><option value="pending">Pending</option><option value="analyzed">Analyzed</option><option value="failed">Failed</option>
        </select>
        <select name="quality" defaultValue={one(params.quality)} aria-label="PR Quality Category" className={select}>
          <option value="">Any quality</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option>
        </select>
        <select name="sort" defaultValue={one(params.sort) || "newest"} aria-label="Sort" className={select}>
          <option value="newest">Newest first</option><option value="risk">Highest risk first</option>
        </select>
        <button className="rounded bg-blue-700 px-3 py-1.5 text-sm text-white">Apply</button>
        {active.length > 0 && (
          <Link href={`/pulls?repo=${repo.id}`} className="text-sm text-blue-700 hover:underline">
            Clear filters ({active.map((k) => `${k}: ${one(params[k])}`).join(", ")})
          </Link>
        )}
      </form>
      <table className="mt-4 w-full overflow-hidden rounded border border-gray-200 bg-white text-left text-sm">
        <thead className="bg-gray-50 text-xs uppercase text-gray-500">
          <tr>
            <th className="p-3">Pull request</th><th className="p-3">Branches</th><th className="p-3">Lines</th><th className="p-3">Author</th>
            <th className="p-3">Risk</th><th className="p-3">New violations</th><th className="p-3">Quality</th><th className="p-3">Status</th>
          </tr>
        </thead>
        <tbody>
          {data.items.length === 0 && (
            <tr><td colSpan={8} className="p-6 text-center text-gray-500">No pull requests match.</td></tr>
          )}
          {data.items.map((p) => (
            <tr key={p.id} className="border-t border-gray-100 hover:bg-gray-50">
              <td className="p-3"><Link href={`/pulls/${p.id}`} className="text-blue-700 hover:underline"><span className="font-mono">#{p.number}</span> {p.title}</Link></td>
              <td className="p-3 font-mono text-xs">{p.head_ref} → {p.base_ref}</td>
              <td className="p-3 font-mono text-xs"><span className="text-green-700">+{p.additions}</span> <span className="text-red-700">−{p.deletions}</span></td>
              <td className="p-3">{p.author}</td>
              <td className="p-3"><Risk probability={p.risk_probability} band={p.risk_band} /></td>
              <td className="p-3">{p.status === "analyzed" ? p.violations : "—"}</td>
              <td className="p-3">{p.quality_category ? <QualityPill value={p.quality_category} /> : "—"}</td>
              <td className="p-3"><StatusPill status={p.status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <nav aria-label="Pages" className="mt-3 flex items-center justify-between text-sm text-gray-600">
        <span>{data.total} pull requests · page {data.page} of {pages}</span>
        <span className="flex gap-2">
          {data.page > 1 && <Link className="rounded border px-2 py-1 hover:bg-gray-100" href={link(data.page - 1)}>Previous</Link>}
          {data.page < pages && <Link className="rounded border px-2 py-1 hover:bg-gray-100" href={link(data.page + 1)}>Next</Link>}
        </span>
      </nav>
    </section>
  );
}
