import type { Metadata } from "next";
import Link from "next/link";
import { api } from "@/lib/api";
import type { Repository } from "@/lib/types";

export const metadata: Metadata = { title: "Repositories" };

// M2 (demo subset of FR2.5): the organization's onboarded repositories. Onboarding is a command.
export default async function RepositoriesPage() {
  const repos = await api<Repository[]>("/api/repositories");
  return (
    <section>
      <h1 className="text-xl font-semibold">Repositories</h1>
      <p className="mt-1 text-sm text-gray-600">Repositories your organization has onboarded.</p>
      {repos.length === 0 ? (
        <p className="mt-6 rounded border border-dashed border-gray-300 bg-white p-6 text-sm text-gray-600">
          No repositories yet. An admin onboards one with <code className="font-mono">ms-hosted onboard owner/repo</code>.
        </p>
      ) : (
        <table className="mt-4 w-full overflow-hidden rounded border border-gray-200 bg-white text-left text-sm">
          <thead className="bg-gray-50 text-xs uppercase text-gray-500">
            <tr><th className="p-3">Repository</th><th className="p-3">Default branch</th><th className="p-3">Risk model</th><th className="p-3">Analyzed PRs</th><th className="p-3">Average risk</th></tr>
          </thead>
          <tbody>
            {repos.map((r) => (
              <tr key={r.id} className="border-t border-gray-100">
                <td className="p-3"><Link className="font-mono text-blue-700 hover:underline" href={`/pulls?repo=${r.id}`}>{r.full_name}</Link></td>
                <td className="p-3 font-mono">{r.default_branch}</td>
                <td className="p-3">{r.model_type === "baseline" ? "Baseline" : "Repository-specific"}</td>
                <td className="p-3">{r.analyzed_pull_requests}</td>
                <td className="p-3 font-mono">{r.average_risk === null ? "—" : r.average_risk.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
